const connectForm = document.querySelector("#connect-form");
const dbUrl = document.querySelector("#db-url");
const connectButton = document.querySelector("#connect-button");
const status = document.querySelector("#status");
const statusText = document.querySelector("#status-text");
const chatForm = document.querySelector("#chat-form");
const messageInput = document.querySelector("#message");
const sendButton = document.querySelector("#send");
const newChatButton = document.querySelector("#new-chat");
const messages = document.querySelector("#messages");
const welcome = document.querySelector("#welcome");
const conversation = document.querySelector("#conversation");
let sourceId = null;
let sessionId = crypto.randomUUID();
let busy = false;

function setStatus(text, state = "") {
  status.className = `status ${state}`;
  statusText.textContent = text;
}
function setBusy(value) {
  busy = value;
  messageInput.disabled = value || !sourceId;
  sendButton.disabled = value || !sourceId;
  newChatButton.disabled = value || !sourceId;
  connectButton.disabled = value;
  dbUrl.disabled = value;
}
function addMessage(text, user = false, handoff = false) {
  welcome.hidden = true;
  const row = document.createElement("div");
  row.className = `message${user ? " user" : ""}`;
  if (!user) {
    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.textContent = "e";
    row.append(avatar);
  }
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = text;
  if (handoff) {
    const label = document.createElement("div");
    label.className = "handoff";
    label.textContent = "Human assistance requested";
    bubble.append(label);
  }
  row.append(bubble);
  messages.append(row);
  conversation.scrollTop = conversation.scrollHeight;
  return row;
}
function resetConversation() {
  sessionId = crypto.randomUUID();
  messages.replaceChildren();
  welcome.hidden = false;
  welcome.querySelector("p").textContent = sourceId
    ? "Your database is connected. What would you like to know?"
    : "Connect a database to start a conversation.";
}
async function post(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok)
    throw new Error(
      typeof result.detail === "string"
        ? result.detail
        : "Something went wrong. Please try again.",
    );
  return result;
}
connectForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy) return;
  setBusy(true);
  setStatus("Connecting...");
  try {
    const result = await post("/connect", { db_url: dbUrl.value.trim() });
    if (typeof result.source_id !== "string")
      throw new Error("The connection response was incomplete.");
    sourceId = result.source_id;
    dbUrl.value = "";
    setStatus("Database connected", "connected");
    connectButton.textContent = "Connect another database";
    resetConversation();
  } catch (error) {
    setStatus(error.message, "error");
  } finally {
    setBusy(false);
    if (sourceId) messageInput.focus();
  }
});
chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = messageInput.value.trim();
  if (!text || !sourceId || busy) return;
  messageInput.value = "";
  messageInput.style.height = "";
  addMessage(text, true);
  setBusy(true);
  const pending = addMessage("Thinking...");
  try {
    const result = await post("/chat", {
      source_id: sourceId,
      session_id: sessionId,
      message: text,
    });
    pending.remove();
    if (typeof result.answer !== "string")
      throw new Error("The response was incomplete.");
    addMessage(result.answer, false, result.handoff === true);
  } catch (error) {
    pending.remove();
    addMessage(error.message);
  } finally {
    setBusy(false);
    messageInput.focus();
  }
});
messageInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    chatForm.requestSubmit();
  }
});
messageInput.addEventListener("input", () => {
  messageInput.style.height = "auto";
  messageInput.style.height = `${Math.min(messageInput.scrollHeight, 130)}px`;
});
document.querySelector("#reveal").addEventListener("click", (event) => {
  const visible = dbUrl.type === "password";
  dbUrl.type = visible ? "text" : "password";
  event.currentTarget.textContent = visible ? "Hide" : "Show";
  event.currentTarget.setAttribute(
    "aria-label",
    visible ? "Hide connection URL" : "Show connection URL",
  );
});
newChatButton.addEventListener("click", () => {
  resetConversation();
  messageInput.focus();
});
