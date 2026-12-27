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
  const [showConnection, setShowConnection] = useState(true);
  const [dark, setDark] = useState(() => {
    try {
      return localStorage.getItem("theme") === "dark";
    } catch {
      return false;
    }
  });
  const conversation = useRef(null);
  const textarea = useRef(null);

  useEffect(() => {
    if (conversation.current)
      conversation.current.scrollTop = conversation.current.scrollHeight;
  }, [messages, busy]);

  function toggleTheme() {
    const next = !dark;
    setDark(next);
    try {
      localStorage.setItem("theme", next ? "dark" : "light");
    } catch {
      // The toggle still works when browser storage is unavailable.
    }
  }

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
      setShowConnection(false);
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
    <div
      data-theme={dark ? "dark" : "light"}
      className="flex h-dvh min-h-0 flex-col overflow-hidden bg-[var(--page)] font-sans text-[16px] text-[var(--text)] min-[800px]:grid min-[800px]:grid-cols-[320px_minmax(0,1fr)]"
    >
      <aside className="shrink-0 border-b border-[var(--border)] bg-[var(--sidebar)] px-4 py-3 min-[800px]:flex min-[800px]:flex-col min-[800px]:border-r min-[800px]:border-b-0 min-[800px]:px-6 min-[800px]:py-7">
        <div className="hidden min-[800px]:block">
          <p className="text-[13px] font-bold tracking-[0.12em] text-[var(--accent)] uppercase">
            Workspace
          </p>
          <h2 className="mt-4 text-[24px] font-bold tracking-tight">
            Database connection
          </h2>
          <p className="mt-2 leading-6 text-[var(--muted)]">
            Connect your data to start a conversation.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowConnection(!showConnection)}
          aria-expanded={showConnection}
          className="flex min-h-11 w-full items-center justify-between text-left font-semibold text-[var(--text)] min-[800px]:hidden"
        >
          <span>{sourceId ? "Database connected" : "Connect a database"}</span>
          <span className="text-sm text-[var(--accent)]">
            {showConnection ? "Close" : "Manage"}
          </span>
        </button>
        <form
          className={`mt-2 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4 min-[800px]:mt-7 min-[800px]:block ${showConnection ? "block" : "hidden"}`}
          onSubmit={connect}
        >
          <label className="mb-2 block text-sm font-semibold" htmlFor="db-url">
            PostgreSQL connection URL
          </label>
          <div className="relative">
            <input
              className="w-full rounded-xl border border-[var(--border)] bg-[var(--input)] py-3 pr-16 pl-3 text-base text-[var(--text)] outline-none focus:border-[var(--accent)] focus:ring-2 focus:ring-[var(--focus)]"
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
              className="absolute top-1/2 right-3 -translate-y-1/2 cursor-pointer text-sm font-semibold text-[var(--accent)]"
              type="button"
              onClick={() => setVisible(!visible)}
              aria-label={
                visible ? "Hide connection URL" : "Show connection URL"
              }
            >
              {visible ? "Hide" : "Show"}
            </button>
          </div>
          <button
            className="mt-3 min-h-11 w-full cursor-pointer rounded-xl bg-[var(--button)] px-4 py-3 font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50"
            type="submit"
            disabled={busy}
          >
            {sourceId ? "Connect another database" : "Connect database"}
          </button>
          <div
            className={`mt-3 flex min-h-5 items-center gap-2 text-sm ${status.kind === "error" ? "text-[var(--error)]" : "text-[var(--muted)]"}`}
            role="status"
          >
            <span
              className={`h-2 w-2 shrink-0 rounded-full ${status.kind === "connected" ? "bg-emerald-500" : "bg-[var(--muted)]"}`}
            />
            <span>{status.text}</span>
          </div>
        </form>
        <p className="mt-auto hidden pt-8 text-sm text-[var(--muted)] min-[800px]:block">
          Prototype Frontend for API Testing
        </p>
      </aside>
      <main className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="flex min-h-[76px] shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] bg-[var(--surface)] px-4 py-3 min-[800px]:min-h-[88px] min-[800px]:px-10">
          <div className="min-w-0">
            <h1 className="text-lg font-bold tracking-tight min-[800px]:text-xl">
              Database assistant
            </h1>
            <p className="mt-0.5 text-sm text-[var(--muted)] min-[800px]:text-base">
              Ask anything about your data
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <button
              className="min-h-11 cursor-pointer rounded-xl border border-[var(--border)] bg-[var(--input)] px-3 text-sm font-semibold text-[var(--text)] min-[800px]:px-4"
              type="button"
              onClick={toggleTheme}
              aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
              aria-pressed={dark}
            >
              <span className="flex items-center gap-2">
                {dark ? (
                  <svg
                    aria-hidden="true"
                    className="h-5 w-5 text-slate-500"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <path d="M20.9 13A8.5 8.5 0 0 1 11 3.1 8.5 8.5 0 1 0 20.9 13Z" />
                  </svg>
                ) : (
                  <svg
                    aria-hidden="true"
                    className="h-5 w-5 text-emerald-400"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <circle cx="12" cy="12" r="4" />
                    <path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42" />
                  </svg>
                )}
                <span>{dark ? "Dark" : "Light"}</span>
              </span>
            </button>
            <button
              className="min-h-11 cursor-pointer rounded-xl border border-[var(--border)] bg-[var(--input)] px-3 text-sm font-semibold text-[var(--text)] disabled:cursor-not-allowed disabled:opacity-45 min-[800px]:px-4"
              type="button"
              disabled={!sourceId || busy}
              onClick={newChat}
            >
              + New chat
            </button>
          </div>
        </header>
        <section
          className="min-h-0 flex-1 overflow-y-auto px-4 py-6 min-[800px]:px-8 min-[800px]:py-10"
          ref={conversation}
          aria-label="Conversation"
          aria-live="polite"
        >
          <div className="mx-auto max-w-[800px]">
            {messages.length === 0 && (
              <div className="py-[8vh] text-center">
                <h2 className="text-3xl font-bold tracking-tight min-[800px]:text-4xl">
                  How can I help?
                </h2>
                <p className="mt-3 text-base leading-7 text-[var(--muted)]">
                  {sourceId
                    ? "Your database is connected. Ask a question to get started."
                    : "Connect a database to start a conversation."}
                </p>
              </div>
            )}
            <div className="flex flex-col gap-5">
              {messages.map((message, index) => (
                <div
                  className={`flex items-start gap-3 ${message.user ? "justify-end" : ""}`}
                  key={index}
                >
                  {!message.user && (
                    <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-[var(--assistant-badge)] text-xs font-bold text-[var(--accent)]">
                      AI
                    </div>
                  )}
                  <div
                    className={`max-w-[88%] rounded-2xl border px-4 py-3 text-base leading-7 whitespace-pre-wrap [overflow-wrap:anywhere] ${message.user ? "border-[var(--user-border)] bg-[var(--user-bubble)]" : "border-[var(--border)] bg-[var(--surface)]"}`}
                  >
                    {message.text}
                    {message.handoff && (
                      <div className="mt-2 text-sm font-semibold text-[var(--handoff)]">
                        Human assistance requested
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {busy && sourceId && messages.length > 0 && (
                <div className="flex items-start gap-3">
                  <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-[var(--assistant-badge)] text-xs font-bold text-[var(--accent)]">
                    AI
                  </div>
                  <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] px-4 py-3 text-base">
                    Thinking...
                  </div>
                </div>
              )}
            </div>
          </div>
        </section>
        <div className="shrink-0 border-t border-[var(--border)] bg-[var(--page)] px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] min-[800px]:border-0 min-[800px]:px-8 min-[800px]:pb-6">
          <form
            className="mx-auto flex max-w-[800px] items-end gap-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-2.5 pl-4 shadow-sm"
            onSubmit={send}
          >
            <label className="sr-only" htmlFor="message">
              Your message
            </label>
            <textarea
              className="min-h-11 max-h-[130px] min-w-0 flex-1 resize-none border-0 bg-transparent py-2.5 text-base text-[var(--text)] outline-none placeholder:text-[var(--muted)]"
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
              className="grid h-11 w-11 shrink-0 cursor-pointer place-items-center rounded-xl bg-[var(--button)] text-xl font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50"
              type="submit"
              aria-label="Send message"
              disabled={!sourceId || busy}
            >
              <svg
                aria-hidden="true"
                className="h-5 w-5"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M5 12h14m-7-7 7 7-7 7" />
              </svg>
            </button>
          </form>
        </div>
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
