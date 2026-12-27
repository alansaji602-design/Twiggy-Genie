
import { useState, useEffect } from "react";
import "./App.css";

const API = (import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");

// MCP connection with JWT authentication
async function callMCP(tool_name, argumentsObj, token) {
  const response = await fetch(`${API}/mcp/call`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`
    },
    body: JSON.stringify({
      tool_name,
      arguments: argumentsObj
    })
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || "MCP tool call failed");
  }

  let result = data.result;

  if (Array.isArray(result)) {
    const textItem = result.find(item => item.text);
    if (textItem) {
      try {
        result = JSON.parse(textItem.text);
      } catch {
        result = textItem.text;
      }
    }
  }

  return result;
}

function App() {
  // Authentication
  const [token, setToken] = useState("");
  const [userId, setUserId] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authMode, setAuthMode] = useState("login");
  const [authLoading, setAuthLoading] = useState(false);
  const [authMessage, setAuthMessage] = useState("");

  // Chat
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      text: "Hi! Welcome to Twiggy Genie 🍔 Tell me which city you want food from. For example: Find restaurants in Bengaluru."
    }
  ]);

  const [restaurants, setRestaurants] = useState([]);
  const [menu, setMenu] = useState([]);
  const [selectedRestaurant, setSelectedRestaurant] = useState(null);
  const [loading, setLoading] = useState(false);

  // Cart
  const [cart, setCart] = useState({
    items: [],
    total_items: 0,
    total_price: 0
  });

  // Orders
  const [orderPreview, setOrderPreview] = useState(null);
  const [currentOrder, setCurrentOrder] = useState(null);
  const [orderLoading, setOrderLoading] = useState(false);
  const [orderMessage, setOrderMessage] = useState("");

  // MCP activity
  const [toolActivity, setToolActivity] = useState([]);
  const [toolLoading, setToolLoading] = useState(false);

  // Register account
  async function registerUser(e) {
    e.preventDefault();

    if (!email.trim() || !password) {
      setAuthMessage("Enter your email and password.");
      return;
    }

    try {
      setAuthLoading(true);
      setAuthMessage("");

      const response = await fetch(`${API}/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password })
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Registration failed");
      }

      setAuthMessage("Account created! Please log in.");
      setAuthMode("login");
    } catch (error) {
      setAuthMessage(error.message);
    } finally {
      setAuthLoading(false);
    }
  }

  // Login
  async function loginUser(e) {
    e.preventDefault();

    if (!email.trim() || !password) {
      setAuthMessage("Enter your email and password.");
      return;
    }

    try {
      setAuthLoading(true);
      setAuthMessage("");

      const response = await fetch(`${API}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password })
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Login failed");
      }

      setToken(data.access_token);
      setUserId(data.user_id);
      setPassword("");
      setAuthMessage("");
      setMessages([
        {
          role: "assistant",
          text: "Welcome back to Twiggy Genie 🍔 Which city would you like to order from?"
        }
      ]);
    } catch (error) {
      setAuthMessage(error.message);
    } finally {
      setAuthLoading(false);
    }
  }

  // Logout
  function logoutUser() {
    setToken("");
    setUserId("");
    setCart({
      items: [],
      total_items: 0,
      total_price: 0
    });
    setRestaurants([]);
    setMenu([]);
    setSelectedRestaurant(null);
    setOrderPreview(null);
    setCurrentOrder(null);
    setToolActivity([]);
    setOrderMessage("");
    setAuthMessage("You have logged out.");
  }

  // MCP tool activity
  function logTool(name) {
    const id = Date.now() + Math.random();

    setToolActivity(previous => [
      { name, status: "Running", id },
      ...previous
    ].slice(0, 8));

    return id;
  }

  // Execute MCP tool
  async function executeTool(name, args) {
    if (!token) {
      throw new Error("Please log in first.");
    }

    setToolLoading(true);
    const activityId = logTool(name);

    try {
      const result = await callMCP(name, args, token);

      setToolActivity(previous =>
        previous.map(item =>
          item.id === activityId
            ? { ...item, status: "Completed" }
            : item
        )
      );

      return result;
    } catch (error) {
      setToolActivity(previous =>
        previous.map(item =>
          item.id === activityId
            ? { ...item, status: "Failed" }
            : item
        )
      );

      throw error;
    } finally {
      setToolLoading(false);
    }
  }

  // Refresh cart
  async function fetchCart() {
    try {
      const data = await executeTool("view_cart", {});

      setCart({
        items: data.items || [],
        total_items: data.total_items || 0,
        total_price: data.total_price || 0
      });
    } catch (error) {
      console.error("Cart error:", error);
    }
  }

  // Load cart after login
  useEffect(() => {
    if (token) {
      fetchCart();
    }
  }, [token]);

  // Search restaurants
  async function searchRestaurants(city) {
    const data = await executeTool("search_restaurants", { city });
    const foundRestaurants = data.restaurants || [];

    setRestaurants(foundRestaurants);

    setMessages(previous => [
      ...previous,
      {
        role: "assistant",
        text: `I found ${data.total ?? foundRestaurants.length} restaurants in ${city}!`
      }
    ]);
  }

  // Load menu
  async function viewMenu(restaurant) {
    try {
      setLoading(true);

      const data = await executeTool("get_menu", {
        restaurant_id: restaurant.id
      });

      setMenu(data.menu || data.dishes || []);
      setSelectedRestaurant(restaurant);
    } catch (error) {
      alert("Couldn't load menu: " + error.message);
    } finally {
      setLoading(false);
    }
  }

  // Add item to cart
  async function addToCart(dish) {
    try {
      await executeTool("add_to_cart", {
        restaurant_id: selectedRestaurant.id,
        dish_id: dish.id,
        quantity: 1
      });

      await fetchCart();

      setOrderPreview(null);
      setOrderMessage("");

      alert(`${dish.name} added to cart!`);
    } catch (error) {
      alert("Unable to add item: " + error.message);
    }
  }

  // Preview order
  async function checkout() {
    try {
      setOrderLoading(true);
      setOrderMessage("");
      setOrderPreview(null);

      const data = await executeTool("preview_order", {});
      setOrderPreview(data);
      setOrderMessage("Please review your order before confirming.");
    } catch (error) {
      setOrderMessage(error.message);
    } finally {
      setOrderLoading(false);
    }
  }

  // Place order
  async function confirmOrder() {
    if (!orderPreview?.confirmation_id) {
      setOrderMessage("Please create an order preview first.");
      return;
    }

    try {
      setOrderLoading(true);
      setOrderMessage("");

      const data = await executeTool("place_order", {
        confirmation_id: orderPreview.confirmation_id
      });

      setCurrentOrder(data.order || data);
      setOrderPreview(null);
      setOrderMessage(data.message || "Order placed successfully!");

      await fetchCart();
    } catch (error) {
      setOrderMessage(error.message);
    } finally {
      setOrderLoading(false);
    }
  }

  // Track order
  async function trackOrder() {
    if (!currentOrder?.order_id) return;

    try {
      setOrderLoading(true);

      const data = await executeTool("track_order", {
        order_id: currentOrder.order_id
      });

      setCurrentOrder(data.order || data);
      setOrderMessage("Order details refreshed.");
    } catch (error) {
      setOrderMessage(error.message);
    } finally {
      setOrderLoading(false);
    }
  }

  // Cancel order
  async function cancelOrder() {
    if (!currentOrder?.order_id) return;

    if (!window.confirm("Are you sure you want to cancel this order?")) {
      return;
    }

    try {
      setOrderLoading(true);

      const data = await executeTool("cancel_order", {
        order_id: currentOrder.order_id
      });

      setCurrentOrder(data.order || data);
      setOrderMessage(data.message || "Order cancelled successfully.");
    } catch (error) {
      setOrderMessage(error.message);
    } finally {
      setOrderLoading(false);
    }
  }

  // Chat handler (powered by Gemini via authenticated /genie/chat)
  async function sendMessage(e) {
    e.preventDefault();

    const text = message.trim();
    if (!text || loading) return;

    const history = messages.slice(-12).map(item => ({
      role: item.role,
      text: item.text
    }));

    setMessages(previous => [
      ...previous,
      { role: "user", text }
    ]);

    setMessage("");
    setLoading(true);

    try {
      const response = await fetch(`${API}/genie/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          message: text,
          history
        })
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Twiggy Genie request failed");
      }

      const executedTools = Array.isArray(data.executed_tools)
        ? data.executed_tools
        : [];
      const toolResults = Array.isArray(data.tool_results)
        ? data.tool_results
        : [];

      if (executedTools.length > 0) {
        setToolActivity(previous => [
          ...executedTools
            .slice()
            .reverse()
            .map(item => ({
              name: item.name,
              status: item.status || "Completed",
              id: Date.now() + Math.random()
            })),
          ...previous
        ].slice(0, 8));
      }

      let latestRestaurants = restaurants;
      let shouldRefreshCart = false;

      for (const entry of toolResults) {
        if (entry.status !== "Completed" || !entry.result) continue;

        if (entry.tool === "search_restaurants") {
          const found = entry.result.restaurants || [];
          latestRestaurants = found;
          setRestaurants(found);
          setSelectedRestaurant(null);
          setMenu([]);
        } else if (entry.tool === "get_menu") {
          const dishes = entry.result.menu || entry.result.dishes || [];
          const restId = entry.result.restaurant_id;
          const matchedRestaurant =
            latestRestaurants.find(r => String(r.id) === String(restId)) ||
            (selectedRestaurant && String(selectedRestaurant.id) === String(restId)
              ? selectedRestaurant
              : restId
                ? { id: restId, name: restId }
                : null);
          setMenu(dishes);
          if (matchedRestaurant) {
            setSelectedRestaurant(matchedRestaurant);
          }
        } else if (entry.tool === "add_to_cart") {
          shouldRefreshCart = true;
          setOrderPreview(null);
          setOrderMessage("");
        } else if (entry.tool === "view_cart") {
          setCart({
            items: entry.result.items || [],
            total_items: entry.result.total_items || 0,
            total_price: entry.result.total_price || 0
          });
        } else if (entry.tool === "preview_order") {
          setOrderPreview(entry.result);
          setOrderMessage("Please review your order before confirming.");
        } else if (entry.tool === "track_order") {
          setCurrentOrder(entry.result.order || entry.result);
          setOrderMessage("Order details refreshed.");
        }
      }

      if (shouldRefreshCart) {
        await fetchCart();
      }

      setMessages(previous => [
        ...previous,
        {
          role: "assistant",
          text: data.reply || "I completed your request."
        }
      ]);
    } catch (error) {
      setMessages(previous => [
        ...previous,
        {
          role: "assistant",
          text: "Sorry, I couldn't complete that request: " + error.message
        }
      ]);
    } finally {
      setLoading(false);
    }
  }

  // LOGIN / REGISTER SCREEN
  if (!token) {
    return (
      <div className="app">
        <header className="header">
          <h1>🍔 Twiggy Genie</h1>
          <span>AI Food Ordering Assistant</span>
        </header>

        <main className="main">
          <section className="chat">
            <h2>
              {authMode === "login" ? "Welcome Back!" : "Create Your Account"}
            </h2>

            <p>
              {authMode === "login"
                ? "Log in to start ordering with Twiggy Genie."
                : "Register to create your Twiggy account."}
            </p>

            <form
              className="chat-form"
              onSubmit={authMode === "login" ? loginUser : registerUser}
            >
              <input
                type="email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                placeholder="Email address"
                required
              />

              <input
                type="password"
                value={password}
                onChange={e => setPassword(e.target.value)}
                placeholder="Password (minimum 8 characters)"
                minLength={authMode === "register" ? 8 : undefined}
                required
              />

              <button type="submit" disabled={authLoading}>
                {authLoading
                  ? "Please wait..."
                  : authMode === "login"
                    ? "Login"
                    : "Create Account"}
              </button>
            </form>

            {authMessage && <p>{authMessage}</p>}

            <button
              onClick={() => {
                setAuthMode(authMode === "login" ? "register" : "login");
                setAuthMessage("");
              }}
            >
              {authMode === "login"
                ? "New user? Register here"
                : "Already registered? Login here"}
            </button>
          </section>
        </main>
      </div>
    );
  }

  // MAIN FOOD ORDERING APP
  return (
    <div className="app">
      <header className="header">
        <h1>🍔 Twiggy Genie</h1>
        <span>AI Food Ordering Assistant</span>

        <div>
          <span>Account: {userId}</span>
          <button onClick={logoutUser}>Logout</button>
        </div>
      </header>

      <main className="main">
        {/* CHAT */}
        <section className="chat">
          <h2>Your Food Assistant</h2>

          <div className="messages">
            {messages.map((item, index) => (
              <div
                key={index}
                className={`message ${item.role}`}
              >
                {item.text}
              </div>
            ))}

            {loading && <p>Searching...</p>}

            {/* RESTAURANTS */}
            {!selectedRestaurant &&
              restaurants.map(restaurant => (
                <div className="message assistant" key={restaurant.id}>
                  <strong>{restaurant.name}</strong>
                  <p>{restaurant.cuisine}</p>
                  <p>
                    ⭐ {restaurant.rating} | Price band: {restaurant.price_band}
                  </p>
                  <p>{restaurant.is_open ? "🟢 Open" : "🔴 Closed"}</p>

                  <button
                    onClick={() => viewMenu(restaurant)}
                    disabled={!restaurant.is_open || loading}
                  >
                    View Menu
                  </button>
                </div>
              ))}

            {/* MENU */}
            {selectedRestaurant && (
              <div>
                <h3>Menu: {selectedRestaurant.name}</h3>

                <button onClick={() => {
                  setSelectedRestaurant(null);
                  setMenu([]);
                }}>
                  Back to Restaurants
                </button>

                {menu.map(dish => (
                  <div className="message assistant" key={dish.id}>
                    <strong>{dish.name}</strong>
                    <p>Price: ₹{dish.price}</p>
                    <p>
                      {dish.veg_type === "veg"
                        ? "🟢 Vegetarian"
                        : "Non-vegetarian"}
                    </p>
                    <button onClick={() => addToCart(dish)}>
                      Add to Cart
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <form className="chat-form" onSubmit={sendMessage}>
            <input
              value={message}
              onChange={e => setMessage(e.target.value)}
              placeholder="Find restaurants in Bengaluru"
              disabled={loading}
            />

            <button type="submit" disabled={loading}>
              Send
            </button>
          </form>
        </section>

        {/* CART */}
        <aside className="cart">
          <h2>🛒 Your Cart</h2>

          {cart.items.length === 0 ? (
            <p>Your cart is empty.</p>
          ) : (
            cart.items.map((item, index) => (
              <div key={index}>
                <strong>{item.dish_name}</strong>
                <p>Quantity: {item.quantity}</p>
                <p>₹{item.unit_price} × {item.quantity}</p>
                <hr />
              </div>
            ))
          )}

          <h3>Total Items: {cart.total_items}</h3>
          <h3>Total: ₹{cart.total_price}</h3>

          <button onClick={fetchCart}>Refresh Cart</button>

          <hr />

          <h2>Checkout</h2>

          <button
            onClick={checkout}
            disabled={orderLoading || cart.items.length === 0}
          >
            {orderLoading ? "Please wait..." : "Checkout"}
          </button>

          {/* ORDER PREVIEW */}
          {orderPreview && (
            <div className="order-preview">
              <h3>Order Preview</h3>

              {(orderPreview.items || []).map((item, index) => (
                <div key={index}>
                  <strong>{item.dish_name}</strong>
                  <p>₹{item.unit_price} × {item.quantity}</p>
                </div>
              ))}

              <h3>Total Items: {orderPreview.total_items}</h3>
              <h3>Total: ₹{orderPreview.total_price}</h3>
              <p>Confirmation valid for 5 minutes.</p>

              <button
                onClick={confirmOrder}
                disabled={orderLoading}
              >
                Confirm & Place Order
              </button>
            </div>
          )}

          {orderMessage && <p>{orderMessage}</p>}

          {/* CURRENT ORDER */}
          {currentOrder && (
            <div className="current-order">
              <h2>🎉 Your Order</h2>
              <p><strong>Order ID:</strong></p>
              <p>{currentOrder.order_id}</p>
              <p><strong>Status:</strong> {currentOrder.status}</p>
              <p><strong>Total:</strong> ₹{currentOrder.total_price}</p>

              <button onClick={trackOrder} disabled={orderLoading}>
                Track Order
              </button>

              {currentOrder.status === "PLACED" && (
                <button onClick={cancelOrder} disabled={orderLoading}>
                  Cancel Order
                </button>
              )}
            </div>
          )}

          <hr />

          {/* MCP TOOL ACTIVITY */}
          <div className="tool-activity">
            <h2>⚙️ MCP Tool Activity</h2>

            {toolActivity.length === 0 ? (
              <p>No tool calls yet.</p>
            ) : (
              toolActivity.map(item => (
                <div key={item.id}>
                  <p>
                    <strong>{item.name}</strong> —{" "}
                    {item.status === "Completed"
                      ? "🟢"
                      : item.status === "Failed"
                        ? "🔴"
                        : "🟡"}{" "}
                    {item.status}
                  </p>
                </div>
              ))
            )}
          </div>
        </aside>
      </main>
    </div>
  );
}

export default App;