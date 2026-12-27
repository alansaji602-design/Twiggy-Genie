"""Turn a message into a small structured request, using rules only.

Used for two things: decisions that must never depend on a model (is this a yes?), and a full
fallback when no model is available. Understands English and common Hinglish.
"""

import re
from dataclasses import asdict, dataclass, field
from difflib import get_close_matches

from app.catalog import catalog, stem, words
from app.domain.guardrails import allergen_labels

_NUMBERS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten".split())}
_NUMBERS |= {"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "couple": 2}
_NUM = r"(\d{1,3}|" + "|".join(_NUMBERS) + r")"

_YES_CORE = {"yes", "yep", "yeah", "yup", "ok", "okay", "sure", "confirm", "confirmed", "haan",
             "han", "haanji", "proceed", "theek", "definitely"}
_YES_EXTRA = {"please", "place", "it", "the", "order", "go", "ahead", "do", "kar", "karo", "kardo",
              "hai", "ji", "that", "thats", "is", "fine", "good", "great", "perfect", "looks",
              "sounds", "and", "now", "buy", "correct", "right", "bhai", "thanks", "thank", "you",
              "i", "am", "im"}
_YES_PHRASES = re.compile(r"^(please )?(place (it|the order|my order)|go ahead|order it|do it|"
                          r"kar do|kardo|order kar do|looks good|sounds good)( please| now)?$")
_NO_CORE = {"no", "nope", "nah", "nahi", "nahin", "cancel", "stop", "dont", "wait", "mat"}
_NO_EXTRA = {"it", "that", "the", "order", "not", "now", "do", "place", "karo", "thanks", "thank",
             "you", "please", "leave", "later", "yet", "this", "bhai", "rehne"}

# Words that carry no food meaning. Anything left over might be a food we do not sell.
_STOP = set("""
halka halki keep stomach upset intolerant intolerance nothing never over above cannot shouldnt
a about above actually add again all allergic allergy also am an and andar another any anyone
anything are around arrive arrives arriving asap at aur avoid be below best bhai bhi bina bit
breakfast bring brunch budget but buy can cant chahiye change chatpata cheap cheaper cheapest
choose could craving de decide delicious deliver delivered delivery dena didnt dinner dish
dishes do does dont dunno eat eating eggetarian ek else evening everyone expensive extra family
fast feel feeling find food for free friends from genie get give good great hai half have having
hello here hey hi high hot hour how hungry i idk if im in inr instead is it item items its jain
jaldi just ka kam kar karna karo ke khana ki know ko kuch lao last later less let lets light
like little look lunch made make mangwa mangwao max maximum maybe me meal medium menu mera meri
mild min mins minus minute minutes more morning mujhe my nahi near nearby need nice night no non
nonveg not now of office ok okay on only option options or order ordering other party people
person persons pick place plain please popular price pure quick quickly rated rating really
recommend recommended replace restaurant restaurants rs rupees same se see send show sir snack
snacks some something somethings soon sorry spicy suggest suggestion surprise swap tak tasty
teekha teekhi than that thats the there these they thing think this those time to today tonight
too top under up upto us usual veg vegan vegetarian very wala wali wanna want we what whatever
whats where which who will with within without would yaar yes you your
""".split())


_NOT_SOLD = set("""pizza burger fries sushi pasta momo dumpling shawarma sandwich taco burrito
steak kebab ramen waffle pancake donut croissant falafel hummus lasagna risotto coffee tea chai
juice coke beer wine milkshake smoothie icecream cake""".split())


@dataclass
class Request:
    intent: str = "unclear"
    dish: str = ""               # menu words, for example "paneer biryani"
    cuisine: str = ""
    restaurant_id: str = ""
    unknown_restaurant: str = ""  # a restaurant name we do not have
    unknown_food: str = ""        # a food word that is on no menu
    max_price: int | None = None
    max_eta: int | None = None
    min_spice: int = 0
    max_spice: int = 5
    quantity: int | None = None
    sort: str = "rating"
    vegetarian_only: bool = False
    meal: str = ""
    avoid: list[str] = field(default_factory=list)  # allergen labels to avoid in this chat
    diet: str = ""                                  # "I am vegetarian" -> stricter for this chat
    adding: bool = False                            # "also add", so keep the current cart
    swap_out: str = ""
    extra: list[dict] = field(default_factory=list)  # more dishes: "a dosa and two chai"
    pick: int = 0                                   # "the second one" from the last list

    def has_signal(self) -> bool:
        """Is there anything to act on? If not, Genie asks one question instead of guessing."""
        return bool(self.dish or self.cuisine or self.restaurant_id or self.unknown_restaurant
                    or self.unknown_food or self.max_price or self.max_eta or self.meal
                    or self.min_spice > 0 or self.max_spice < 5 or self.sort != "rating"
                    or self.avoid or self.diet or self.vegetarian_only)

    def as_dict(self) -> dict:
        return asdict(self)


def normalise(text: str) -> str:
    text = text.lower().replace("’", "'").replace("'", "")
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s₹?&,.-]", " ", text)).strip()


def is_yes(text: str) -> bool:
    """True only for a message that is nothing but agreement. 'Yes, but...' is not a yes."""
    text = normalise(text)
    if "?" in text or not (tokens := words(text)) or re.search(r"\d", text):
        return False
    if _YES_PHRASES.match(" ".join(tokens)):
        return True
    return bool(_YES_CORE & set(tokens)) and set(tokens) <= _YES_CORE | _YES_EXTRA


def is_no(text: str) -> bool:
    tokens = set(words(normalise(text)))
    return bool(tokens & _NO_CORE) and tokens <= _NO_CORE | _NO_EXTRA


def parse(message: str) -> Request:
    # "yes, but make it two" -> "make it two". A leading "no" only counts before a comma, because
    # "no nuts" is an allergy, not a refusal.
    text = re.sub(r"^(?:(?:yes|yeah|ok|okay|sure|haan)\b[ ,.]*|no,\s*)(but |and |instead )?", "",
                  normalise(message)) or normalise(message)
    r = Request()
    text = _read_restaurant(r, text)  # first, so the 41 in "Dosa House 41" is not a quantity
    text = _read_limits(r, text)
    _read_food(r, text)
    r.intent = _intent(r, text)
    if r.intent == "order":
        _read_several_dishes(r, text)
    return r


def _number(token: str) -> int:
    return int(token) if token.isdigit() else _NUMBERS[token]


def _read_limits(r: Request, text: str) -> str:
    """Read price, time, spice, diet, allergies and quantity. Returns the text without them."""

    def take(pattern: str):
        nonlocal text
        if match := re.search(pattern, text):
            text = text[:match.start()] + " " + text[match.end():]
        return match

    if m := take(r"\b(\d{1,3})\s*-?\s*(minutes?|mins?)\b"):
        r.max_eta = int(m[1])
    elif take(r"\bhalf an hour\b"):
        r.max_eta = 30
    if m := (take(r"\b(?:nothing|not|no|never|dont go) (?:over|above|more than|beyond)"
                  r"\s*(?:rs\.?|₹|inr)?\s*(\d{2,5})\b")
             or take(r"\b(?:under|below|less than|within|upto|up to|max|maximum|around|"
                  r"budget(?: of| is)?|not more than|cheaper than|at most)"
                  r"\s*(?:rs\.?|₹|inr)?\s*(\d{2,5})\b(?:\s*(?:rs|rupees|bucks))?")
             or take(r"(?:₹|\brs\.?)\s*(\d{2,5})\b(?:\s*(?:ke andar|se kam|tak))?")
             or take(r"\b(\d{2,5})\s*(?:rs|rupees|rupaye|₹)?\s*"
                     r"(?:ke andar|se kam|tak|or less|max)\b")):
        r.max_price = int(m[1])

    if take(r"\b(less spicy|not (too |very |so )?spicy|non spicy|no spice|kam teekha|mild(er)?"
            r"|light|bland|halka|(spicy|teekha|teekhi) (nahi|nahin|mat))\b"):
        r.max_spice = 2
    elif take(r"\b(extra |very |really |super )?(spicy|spicier|teekha|teekhi|fiery|chatpata)\b"):
        r.min_spice = 4
    if take(r"\b(quick(ly|est)?|fast(est)?|asap|jaldi|soon|hurry)\b"):
        r.sort = "eta"
    elif take(r"\b(cheap(er|est)?|sasta)\b"):
        r.sort = "price"

    if take(r"\bvegan\b"):
        r.diet, r.avoid = "veg", ["dairy", "egg"]
    if take(r"\b(non ?-?veg(etarian)?)\b"):
        pass  # never loosens a stricter profile
    elif take(r"\bjain\b"):
        r.diet = "jain"
    elif take(r"\bi ?a?m (a |pure )?(veg|vegetarian)\b"):
        r.diet = "veg"
    elif take(r"\b(pure veg|vegetarian)\b"):
        r.vegetarian_only = True
    elif re.search(r"\bveg\b", text) and not re.search(r"\bveg (dum|hakka|manchurian|thali)", text):
        take(r"\bveg\b")
        r.vegetarian_only = True

    text = _read_allergies(r, text)

    if m := take(r"\b(first|second|third|fourth|fifth|1st|2nd|3rd|4th|5th)(?: one)?\b"):
        order = ("first", "second", "third", "fourth", "fifth", "1st", "2nd", "3rd", "4th", "5th")
        r.pick = order.index(m[1]) % 5 + 1
    if m := take(rf"\bfor {_NUM}\b(?: people| persons?)?"):
        r.quantity = _number(m[1])
    elif m := (take(rf"^\s*(?:please )?{_NUM} kar ?do\b")
               or take(rf"\b(?:make|change|set) (?:it|that|them|this|the quantity|quantity)"
                       rf"(?: to)? {_NUM}\b")):
        r.quantity, r.intent = _number(m[1]), "set_quantity"
    elif m := take(r"\b(?:x ?(\d{1,2})|(\d{1,2}) ?x)\b"):
        r.quantity = int(m[1] or m[2])
    elif (m := re.search(rf"\b{_NUM}\b(?! kar)", text)) and _is_quantity(m[1], text[m.end():]):
        r.quantity = _number(m[1])
    if m := take(r"\b(breakfast|lunch|dinner|brunch|snacks?)\b"):
        r.meal = m[1].rstrip("s")
    return text


_AVOID = re.compile(
    r"\b(?:(?P<verb>(?:can ?not|cant|dont|do not|must not|shouldnt|never|not) "
    r"(?:have|eat|want|take|like|do|allowed))|allergic to|allergy to|no|without|avoid|minus|bina|"
    r"free of|free from)\s+(?P<rest>[\w ,&]+)")


def _read_allergies(r: Request, text: str) -> str:
    """'no peanuts or milk', 'I can't have gluten', 'lactose intolerant', 'dairy free'."""
    avoid, start = set(r.avoid), 0
    while match := _AVOID.search(text, start):
        rest, found = match["rest"], False
        # After the first word, only a comma, "and" or "or" continues the list. Without that,
        # "no peanuts paneer tikka" would read paneer as a second allergy.
        while word := re.match(r"\s*(?:(?:,|&|and\b|or\b)\s*)" + ("+" if found else "*")
                               + r"(?:any )?([a-z]+(?: nuts?\b)?)", rest):
            if not (labels := allergen_labels(word[1])):
                break
            avoid |= labels
            rest, found = rest[word.end():], True
        if not found:
            if match["verb"]:  # "I don't want onion" is not a wish for onion
                rest = re.sub(r"^\s*\w+", "", rest)
            else:
                start = match.start("rest")
                continue
        text = f"{text[:match.start()]} {rest}{text[match.end():]}"
        start = match.start()
    for pattern in (r"\b(\w+(?: nuts?)?)[ -](?:free|allergy|intoleran\w+)\b",
                    r"\b(\w+) (?:nahi|mat)\b"):
        for match in list(re.finditer(pattern, text)):
            if labels := allergen_labels(match[1]):
                avoid |= labels
                text = text.replace(match[0], " ", 1)
    r.avoid = sorted(avoid)
    return text


def _read_restaurant(r: Request, text: str) -> str:
    """Find a restaurant name, known or not, and return the text without it."""
    flat = " ".join(re.findall(r"[a-z0-9₹]+", text))
    brands = set()
    for x in catalog().restaurants.values():
        name = " ".join(re.findall(r"[a-z0-9]+", x["name"].lower()))
        if re.search(rf"\b{re.escape(name)}\b", flat):
            r.restaurant_id = x["id"]
            return flat.replace(name, " ", 1)
        brands.add(" ".join(name.split()[:-1]))
    if m := re.search(r"\b(?:from|at)\s+((?:[a-z]+ ){0,3}[a-z]+(?: \d+)?)\b", flat):
        phrase = m[1]
        for brand in brands:
            if hit := re.search(rf"\b{re.escape(brand)}(?: \d+)?\b", phrase):
                r.unknown_restaurant = hit[0].title()
                return flat.replace(hit[0], " ", 1)
    return text


def _is_quantity(number: str, after: str) -> bool:
    """'do' is Hindi for two but also an English verb, so it only counts right before a dish."""
    if number == "do":
        next_word = words(after)[:1]
        return bool(next_word) and stem(next_word[0]) in catalog().dish_words
    return _number(number) <= 50


def _read_food(r: Request, text: str) -> None:
    tokens = [stem(w) for w in words(text)]
    for cuisine in catalog().cuisines:
        parts = [stem(w) for w in words(cuisine)]
        if cuisine != "Biryani" and all(p in tokens for p in parts):
            r.cuisine = cuisine
            tokens = [t for t in tokens if t not in parts]
    if not r.cuisine and {"sweet", "meetha", "mithai"} & set(tokens):
        r.cuisine = "Desserts"
        tokens = [t for t in tokens if t not in ("sweet", "meetha", "mithai")]
    menu_words = catalog().dish_words
    dish, unknown = [], []
    for token in tokens:
        if token in menu_words and token != "veg":
            dish.append(token)
        elif token in _STOP or token + "s" in _STOP or len(token) < 3:
            continue
        elif len(token) >= 5 and (near := get_close_matches(token, menu_words, 1, 0.8)):
            dish.append(near[0])
        else:
            unknown.append(token)
    r.dish = " ".join(dict.fromkeys(dish))
    if r.dish or r.cuisine:
        return
    # A famous food we do not sell is always worth saying. Any other leftover word is treated as a
    # food only when it is all we have, so "keep it below 250" is not a search for "keep".
    if famous := [w for w in unknown if w in _NOT_SOLD]:
        r.unknown_food = " ".join(famous)
    elif 0 < len(unknown) <= 2 and not r.has_signal() and not re.search(
            r"\b(dont|not|never|help|decide|confused|idea)\b", text):
        r.unknown_food = " ".join(unknown)


def _read_several_dishes(r: Request, text: str) -> None:
    """'2 masala dosa and a gulab jamun' -> two dishes, each with its own quantity."""
    items = []
    for part in re.split(r"\s*(?:,|&|\band\b|\baur\b|\bplus\b)\s*", text):
        one = Request()
        _read_food(one, part)
        if one.dish:
            number = re.search(rf"\b{_NUM}\b", part)
            items.append({"dish": one.dish, "quantity": _number(number[1]) if number else 1})
    if len(items) > 1:
        r.dish, r.extra = items[0]["dish"], items[1:]
        r.quantity = items[0]["quantity"]


def _intent(r: Request, text: str) -> str:
    def says(pattern: str) -> bool:
        return bool(re.search(pattern, text))

    if r.intent == "set_quantity":
        return "set_quantity"
    if r.pick:
        return "pick"
    if m := re.search(r"\b(?:swap|replace|change)\s+(?:the |my )?(.+?)\s+(?:for|with|to)\b", text):
        known = {stem(w) for w in words(m[1])} & catalog().dish_words
        r.swap_out = " ".join(known)
        r.dish = " ".join(w for w in r.dish.split() if w not in known)
        return "swap"
    if says(r"\binstead\b") and not r.dish and not r.cuisine:
        return "swap"
    if says(r"\bmake (it|this|that)\b") and not r.dish and (r.max_spice < 5 or r.min_spice > 0):
        return "swap"
    if says(r"\b(empty|clear)\b.*\bcart\b"):
        return "clear_cart"
    if says(r"\b(remove|delete|hata|take out)\b"):
        return "remove"
    if says(r"\bcancel\b.*\border\b|\border\b.*\bcancel\b"):
        return "cancel_order"
    if says(r"\b(track|status|kahan|kaha)\b|\bwhere\b.*\b(order|food)\b"):
        return "track"
    if says(r"\b(usual|same as last|last order|order (that |it )?again|reorder|same again)\b"):
        return "usual"
    if says(r"\b(my|the|show|view|see|whats in).{0,8}\bcart\b"):
        return "show_cart"
    if says(r"\b(checkout|check out|place (the |my )?order|p?review)\b"):
        return "checkout"
    r.adding = says(r"\b(also|add|too|as well|aur|bhi|along with)\b")
    ordering = says(r"\b(order|get me|i want|bring|send|how about|what about|bhej|mangwa\w*)\b")
    if says(r"\b(popular|trending|top rated|best rated)\b"):
        return "order" if ordering else "browse"
    if r.has_signal():
        looking = says(r"\b(show|suggest|recommend|options?|list|browse|which|what|any)\b|\?"
                       r"|\bdo you have\b")
        if looking and not ordering and not r.adding:
            return "browse"
        return "order"
    if says(r"^(hi|hello|hey|namaste|thanks|thank you)\b|^help$"):
        return "greet"
    return "unclear"


def describe(r: Request) -> str:
    """The request in plain words, for replies such as 'I looked for ...'."""
    parts = [r.dish or r.cuisine.lower() or r.unknown_food or r.meal or "food"]
    if r.min_spice > 0:
        parts.insert(0, "spicy")
    if r.max_spice < 5:
        parts.insert(0, "mild")
    if r.max_price:
        parts.append(f"under ₹{r.max_price}")
    if r.max_eta:
        parts.append(f"within {r.max_eta} minutes")
    return " ".join(parts)

