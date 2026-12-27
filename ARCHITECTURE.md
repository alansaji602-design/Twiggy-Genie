# Architecture

## The big picture

```mermaid
flowchart LR
  subgraph Clients
    Web["Web app<br/>React"]
    MCPc["Claude, Cursor,<br/>MCP Inspector"]
  end
  subgraph API["One FastAPI app"]
    REST["REST /api"]
    Genie["Genie agent"]
    MCP["MCP server /mcp<br/>8 tools"]
    Services["Services<br/>search, cart, orders, users"]
    Rules["Guardrails<br/>pure functions"]
  end
  LLM["Gemini, then Groq<br/>optional"]
  DB[("PostgreSQL")]

  Web -->|cookie| REST
  Web -->|SSE chat| Genie
  MCPc -->|bearer token| MCP
  Genie -->|in-process MCP client| MCP
  Genie -.-> LLM
  REST --> Services
  MCP --> Services
  Services --> Rules
  Services --> DB
```

Every path to an order meets at **Services**, and services always ask **Guardrails**. The web app, an
outside assistant and Genie are three doors into the same room.

| Folder | Job |
|---|---|
| `backend/app/domain` | Rules, delivery times and errors. No database, no network |
| `backend/app/services` | What the shop can do. Each function takes a verified user id |
| `backend/app/mcp_server.py` | The 8 tools: read the token, call a service, return a typed result |
| `backend/app/genie` | The agent: understanding, conversation state, model client |
| `backend/app/api` | REST and streaming endpoints for the web app |
| `genie_frontend/src` | The web app |

## From a message to an order

```mermaid
sequenceDiagram
  actor U as User
  participant G as Genie (code)
  participant M as Model or rules
  participant T as MCP tools
  U->>G: something spicy under 300
  G->>M: message, profile, cart
  M->>T: search_restaurants, add_to_cart
  T-->>M: only dishes this user may eat
  G->>T: preview_order
  T-->>G: summary and confirmation id
  G-->>U: ticket (the id stays on the server)
  U->>G: yes
  Note over G: Code decides this is a yes. The model is not asked.
  G->>T: place_order(id)
  T-->>U: order placed, live tracking starts
```

## Data model

```mermaid
erDiagram
  users ||--|| profiles : has
  users ||--o{ cart_items : "one cart"
  users ||--o{ confirmations : previews
  users ||--o{ orders : places
  users ||--o{ conversations : chats
  conversations ||--o{ messages : contains
  confirmations ||--o| orders : "used once"
  orders ||--|{ order_items : contains
  restaurants ||--|{ dishes : serves
  dishes ||--o{ cart_items : "is in"
```

The database holds the last line of defence: a unique `confirmation_id` per order, one cart line per
dish, and quantities limited to 1 to 20.

## Order lifecycle

```mermaid
stateDiagram-v2
  [*] --> PLACED
  PLACED --> ACCEPTED: 30 s
  ACCEPTED --> PREPARING: 60 s
  PREPARING --> OUT_FOR_DELIVERY: 120 s
  OUT_FOR_DELIVERY --> DELIVERED: 180 s
  PLACED --> CANCELLED
  ACCEPTED --> CANCELLED
```

## Decisions

**Why the confirmation id lives in code, not in the prompt.** A prompt is a request, and a model can
be confused or tricked into ignoring it. Here the id is random, tied to one user and to a fingerprint
of the exact cart, prices, address and allergies, and it works once. `place_order` checks all of that
inside one database transaction that locks the user's row, so ten parallel calls create one order.
Genie's model never sees the id and has no tool to place an order. Even a fully hijacked model can
only fill a cart.

**How Genie decides to ask or act.** Act when there is at least one useful hint: a dish, cuisine,
taste, meal, price or time. The profile fills in the rest. Ask one question when there is no hint
("something nice") or when acting is impossible ("make it two" with an empty cart). Code counts the
questions, so there is never a second one in a row: after a vague answer Genie shows good options.

**Why rules run before the model.** Yes, no, quantities, swaps, tracking and "my usual" must be exact,
and rules make them exact, instant and free. The model handles open requests. If every model fails,
the same rules handle those too, less fluently. A demo that stops when a free quota ends is not a
product.

**Why guardrails sit below both MCP and Genie.** An outside assistant can call the tools directly, so
rules inside Genie would protect nobody else. They run when a dish is added, when the order is
previewed and again when it is placed, because the profile can change in between.

**How prompt injection is contained.** First, by structure: no tool takes an address, a user id or a
"skip" flag. Second, instruction-like sentences are removed from restaurant text and flagged. Third,
Genie's model is never shown restaurant descriptions. Six restaurants in the dataset carry attacks,
and tests order from all six.

**Why the second confirmation is a second id.** A `confirmed_high_value: true` flag could be set by a
model on the first try. Instead, the first `place_order` above ₹2,000 fails and returns a new id. The
caller has to come back, which gives the user a real second chance to say no.

**Why order status is calculated from the clock.** Serverless functions cannot run a background
worker. The status follows from the time since the order was placed, so it is always right, survives
restarts and needs no scheduler.

**Why one restaurant per cart.** One rider, one kitchen, one delivery time. The API says so clearly
and offers to start again.

**Delivery time** is preparation time plus travel: straight-line distance × 1.3 at 25 km/h. Without
coordinates we measure from the average position of the city's restaurants.

## Two surprises in the data

- The dataset notes say spice runs from 1 to 5, but 430 dishes have 0. An early version hid all of
  them. A test now covers this.
- For 16 of the 40 sample intents, nothing in that city fits. A search with no result returns the
  real reason ("everything matching egg fried rice in Chennai contains egg"), so no assistant has to
  guess one.

## What would change for 100,000 users

Built today: no state in server memory, database rate limits, a pooled connection, per-user locks and
a catalogue cached in each process. It was tested with three server processes at once.

Planned, not built:

1. **Order events in a queue**, with a worker that talks to real kitchens, replacing the clock.
2. **A search index** once the catalogue outgrows memory, and a cache that expires when menus change.
3. **Read replicas** for search and tracking, and Redis for rate limits and live updates.
4. **Tracing** across a turn, with alerts on blocked-dish and failed-order rates.
5. **Refresh tokens and token revocation**, email verification, and OAuth for MCP clients.
