import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

async function post(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      typeof result.detail === "string"
        ? result.detail
        : "Something went wrong. Please try again.",
    );
  }
  return result;
}

function App() {
  const [dbUrl, setDbUrl] = useState("");
  const [visible, setVisible] = useState(false);
  const [sourceId, setSourceId] = useState(null);
  const [sessionId, setSessionId] = useState(() => crypto.randomUUID());
  const [status, setStatus] = useState({ text: "Not connected", kind: "" });
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const conversation = useRef(null);
  const textarea = useRef(null);

  useEffect(() => {
    if (conversation.current)
      conversation.current.scrollTop = conversation.current.scrollHeight;
  }, [messages, busy]);

  function newChat() {
    setSessionId(crypto.randomUUID());
    setMessages([]);
    setInput("");
  }

  async function connect(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setStatus({ text: "Connecting...", kind: "" });
    try {
      const result = await post("/connect", { db_url: dbUrl.trim() });
      if (typeof result.source_id !== "string")
        throw new Error("The connection response was incomplete.");
      setSourceId(result.source_id);
      setDbUrl("");
      setStatus({ text: "Database connected", kind: "connected" });
      newChat();
    } catch (error) {
      setStatus({ text: error.message, kind: "error" });
    } finally {
      setBusy(false);
    }
  }

  async function send(event) {
    event.preventDefault();
    const text = input.trim();
    if (!text || !sourceId || busy) return;
    setInput("");
    if (textarea.current) textarea.current.style.height = "";
    setMessages((previous) => [...previous, { text, user: true }]);
    setBusy(true);
    try {
      const result = await post("/chat", {
        source_id: sourceId,
        session_id: sessionId,
        message: text,
      });
      if (typeof result.answer !== "string")
        throw new Error("The response was incomplete.");
      setMessages((previous) => [
        ...previous,
        { text: result.answer, handoff: result.handoff === true },
      ]);
    } catch (error) {
      setMessages((previous) => [...previous, { text: error.message }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">e</span>ekam
        </div>
        <div className="sidebar-copy">
          <span className="eyebrow">Your workspace</span>
          <h2>
            Connected to
            <br />
            your data.
          </h2>
          <p>Ask questions and get answers from your database.</p>
        </div>
        <form className="connection" onSubmit={connect}>
          <label htmlFor="db-url">PostgreSQL connection URL</label>
          <div className="input-wrap">
            <input
              id="db-url"
              type={visible ? "text" : "password"}
              placeholder="postgresql://..."
              required
              autoComplete="off"
              spellCheck="false"
              disabled={busy}
              value={dbUrl}
              onChange={(event) => setDbUrl(event.target.value)}
            />
            <button
              className="reveal"
              type="button"
              onClick={() => setVisible(!visible)}
              aria-label={
                visible ? "Hide connection URL" : "Show connection URL"
              }
            >
              {visible ? "Hide" : "Show"}
            </button>
          </div>
          <button className="primary" type="submit" disabled={busy}>
            {sourceId ? "Connect another database" : "Connect database"}
          </button>
          <div className={`status ${status.kind}`} role="status">
            <span className="dot" />
            <span>{status.text}</span>
          </div>
        </form>
        <div className="sidebar-footer">Sessions expire automatically.</div>
      </aside>
      <main className="main">
        <header className="topbar">
          <div>
            <strong>Database assistant</strong>
            <span>Ask anything about your data</span>
          </div>
          <button
            className="new-chat"
            type="button"
            disabled={!sourceId || busy}
            onClick={newChat}
          >
            + New chat
          </button>
        </header>
        <section
          className="conversation"
          ref={conversation}
          aria-label="Conversation"
          aria-live="polite"
        >
          <div className="inner">
            {messages.length === 0 && (
              <div className="welcome">
                <div className="welcome-icon">✳</div>
                <span className="eyebrow">A little clarity, on demand</span>
                <h1>
                  Good questions.
                  <br />
                  <em>Grounded answers.</em>
                </h1>
                <p>
                  {sourceId
                    ? "Your database is connected. What would you like to know?"
                    : "Connect a database to start a conversation."}
                </p>
              </div>
            )}
            <div className="messages">
              {messages.map((message, index) => (
                <div
                  className={`message${message.user ? " user" : ""}`}
                  key={index}
                >
                  {!message.user && <div className="avatar">e</div>}
                  <div className="bubble">
                    {message.text}
                    {message.handoff && (
                      <div className="handoff">Human assistance requested</div>
                    )}
                  </div>
                </div>
              ))}
              {busy && sourceId && messages.length > 0 && (
                <div className="message">
                  <div className="avatar">e</div>
                  <div className="bubble">Thinking...</div>
                </div>
              )}
            </div>
          </div>
        </section>
        <div className="composer-area">
          <form className="composer" onSubmit={send}>
            <label className="visually-hidden" htmlFor="message">
              Your message
            </label>
            <textarea
              id="message"
              ref={textarea}
              rows="1"
              maxLength="6000"
              placeholder="Ask a question..."
              disabled={!sourceId || busy}
              value={input}
              onChange={(event) => {
                setInput(event.target.value);
                event.target.style.height = "auto";
                event.target.style.height = `${Math.min(event.target.scrollHeight, 130)}px`;
              }}
              onKeyDown={(event) => {
                if (
                  event.key === "Enter" &&
                  !event.shiftKey &&
                  !event.nativeEvent.isComposing
                ) {
                  event.preventDefault();
                  event.currentTarget.form.requestSubmit();
                }
              }}
            />
            <button
              className="send"
              type="submit"
              aria-label="Send message"
              disabled={!sourceId || busy}
            >
              ↑
            </button>
          </form>
          <p className="hint">Answers are based on the connected database.</p>
        </div>
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
