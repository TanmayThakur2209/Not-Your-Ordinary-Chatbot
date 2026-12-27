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
    <div className="min-h-screen bg-[#f6f8f3] text-[#253b33] font-sans text-sm flex flex-col min-[701px]:grid min-[701px]:grid-cols-[300px_1fr]">
      <aside className="flex flex-col border-b border-[#dfe7df] bg-[#edf2e9] p-[18px] min-[701px]:border-b-0 min-[701px]:border-r min-[701px]:border-[#e0e8dc] min-[701px]:px-[25px] min-[701px]:py-8">
        <div className="flex items-center gap-2.5 text-xl font-bold tracking-[-0.7px]">
          <span className="grid h-[34px] w-[34px] place-items-center rounded-[11px] bg-[#486f58] font-serif text-[25px] font-normal text-white">
            e
          </span>
          ekam
        </div>
        <div className="mt-[18px] mb-3 min-[701px]:mt-9 min-[701px]:mb-[22px]">
          <span className="text-[10px] font-bold tracking-[1.5px] uppercase text-[#75867a]">
            Your workspace
          </span>
          <h2 className="my-[6px] font-serif text-[23px] leading-[1.05] min-[701px]:my-3 min-[701px]:text-[27px]">
            Connected to
            <br />
            your data.
          </h2>
          <p className="leading-[1.6] text-[#718078]">
            Ask questions and get answers from your database.
          </p>
        </div>
        <form
          className="rounded-[14px] border border-[#dce6d9] bg-[#f9fbf7] p-3 min-[701px]:p-[18px]"
          onSubmit={connect}
        >
          <label
            className="mb-[9px] block text-xs font-semibold"
            htmlFor="db-url"
          >
            PostgreSQL connection URL
          </label>
          <div className="relative">
            <input
              className="w-full rounded-lg border border-[#d9e3d7] bg-white py-[11px] pr-[38px] pl-[11px] text-xs text-[#253b33] outline-none focus:border-[#80a48b] focus:ring-3 focus:ring-[#dceade]"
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
              className="absolute top-[5px] right-[5px] cursor-pointer border-0 bg-transparent p-[6px] text-[11px] text-[#6c7d71]"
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
            className="mt-3 w-full cursor-pointer rounded-lg border-0 bg-[#476d56] p-[11px] font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50"
            type="submit"
            disabled={busy}
          >
            {sourceId ? "Connect another database" : "Connect database"}
          </button>
          <div
            className={`mt-[14px] flex min-h-[18px] items-center gap-[7px] text-xs ${status.kind === "error" ? "text-[#a3463f]" : "text-[#75867a]"}`}
            role="status"
          >
            <span
              className={`h-[7px] w-[7px] shrink-0 rounded-full ${status.kind === "connected" ? "bg-[#5b9a6c]" : "bg-[#b4beb2]"}`}
            />
            <span>{status.text}</span>
          </div>
        </form>
        <div className="mt-auto hidden pt-[30px] text-[11px] leading-relaxed text-[#95a399] min-[701px]:block">
          Sessions expire automatically.
        </div>
      </aside>
      <main className="flex h-[65vh] min-h-[450px] min-w-0 flex-col min-[701px]:h-screen min-[701px]:min-h-0">
        <header className="flex h-[60px] shrink-0 items-center justify-between border-b border-[#dfe7df] bg-[#f9fbf7] px-5 min-[701px]:h-[78px] min-[701px]:px-[42px]">
          <div>
            <strong className="text-[13px]">Database assistant</strong>
            <span className="mt-1 block text-[11px] text-[#98a69c]">
              Ask anything about your data
            </span>
          </div>
          <button
            className="cursor-pointer rounded-lg border border-[#dce6dc] bg-white px-[13px] py-[9px] text-xs font-semibold text-[#587061] disabled:cursor-not-allowed disabled:opacity-45"
            type="button"
            disabled={!sourceId || busy}
            onClick={newChat}
          >
            + New chat
          </button>
        </header>
        <section
          className="flex-1 overflow-auto px-[18px] py-[25px] min-[701px]:px-6 min-[701px]:py-[42px]"
          ref={conversation}
          aria-label="Conversation"
          aria-live="polite"
        >
          <div className="mx-auto max-w-[750px]">
            {messages.length === 0 && (
              <div className="py-[6vh] text-center min-[701px]:pt-[8vh] min-[701px]:pb-[30px]">
                <div className="mx-auto mb-[18px] grid h-12 w-12 place-items-center rounded-[17px] bg-[#e5efe2] text-[21px] text-[#5d8266]">
                  ✳
                </div>
                <span className="text-[10px] font-bold tracking-[1.5px] uppercase text-[#75867a]">
                  A little clarity, on demand
                </span>
                <h1 className="mt-[13px] mb-3 font-serif text-[38px] leading-[1.1] tracking-[-1px] min-[701px]:text-5xl">
                  Good questions.
                  <br />
                  <em className="font-normal text-[#779c7c]">
                    Grounded answers.
                  </em>
                </h1>
                <p className="leading-[1.7] text-[#89988d]">
                  {sourceId
                    ? "Your database is connected. What would you like to know?"
                    : "Connect a database to start a conversation."}
                </p>
              </div>
            )}
            <div className="flex flex-col gap-[22px]">
              {messages.map((message, index) => (
                <div
                  className={`flex items-start gap-[11px] ${message.user ? "justify-end" : ""}`}
                  key={index}
                >
                  {!message.user && (
                    <div className="grid h-[30px] w-[30px] shrink-0 place-items-center rounded-[10px] bg-[#e5efe2] font-serif text-xl text-[#5d8266]">
                      e
                    </div>
                  )}
                  <div
                    className={`max-w-[85%] border px-4 py-[13px] leading-[1.65] whitespace-pre-wrap [overflow-wrap:anywhere] ${message.user ? "rounded-[15px_3px_15px_15px] border-[#e8f0e5] bg-[#e8f0e5]" : "rounded-[3px_15px_15px_15px] border-[#e1e9df] bg-white"}`}
                  >
                    {message.text}
                    {message.handoff && (
                      <div className="mt-[7px] text-[11px] font-bold text-[#9b7047]">
                        Human assistance requested
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {busy && sourceId && messages.length > 0 && (
                <div className="flex items-start gap-[11px]">
                  <div className="grid h-[30px] w-[30px] shrink-0 place-items-center rounded-[10px] bg-[#e5efe2] font-serif text-xl text-[#5d8266]">
                    e
                  </div>
                  <div className="max-w-[85%] rounded-[3px_15px_15px_15px] border border-[#e1e9df] bg-white px-4 py-[13px] leading-[1.65] whitespace-pre-wrap [overflow-wrap:anywhere]">
                    Thinking...
                  </div>
                </div>
              )}
            </div>
          </div>
        </section>
        <div className="px-[18px] pb-[18px] min-[701px]:px-6 min-[701px]:pb-[25px]">
          <form
            className="mx-auto flex max-w-[750px] items-end gap-2.5 rounded-[14px] border border-[#dce6db] bg-white py-2.5 pr-2.5 pl-[17px] shadow-[0_5px_20px_#3b604009]"
            onSubmit={send}
          >
            <label className="sr-only" htmlFor="message">
              Your message
            </label>
            <textarea
              className="min-h-[39px] max-h-[130px] flex-1 resize-none border-0 bg-transparent py-2.5 text-[#253b33] outline-none placeholder:text-[#a2aea4]"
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
              className="h-[39px] w-[39px] shrink-0 cursor-pointer rounded-[10px] border-0 bg-[#476d56] text-lg text-white disabled:cursor-not-allowed disabled:opacity-50"
              type="submit"
              aria-label="Send message"
              disabled={!sourceId || busy}
            >
              ↑
            </button>
          </form>
          <p className="mt-3 text-center text-[10px] text-[#a6b1a7]">
            Answers are based on the connected database.
          </p>
        </div>
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
