// src/components/ChatWidget.jsx
// Floating chat box (bottom-right). Sends questions to POST /api/assistant/chat.
import React, { useEffect, useRef, useState } from "react";
import axios from "axios";

const SUGGESTIONS = [
  "Does the Tandoori Paneer Pizza contain nuts?",
  "What does Subway have?",
  "How much is the delivery fee?",
  "How long do refunds take?",
];

const WELCOME = {
  role: "assistant",
  content:
    "Hi! I'm the Munchies assistant. Ask me about dishes, ingredients, allergens, prices, delivery or refunds.",
};

export default function ChatWidget() {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([WELCOME]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading, open]);

  const send = async (text) => {
    const message = (text ?? input).trim();
    if (!message || loading) return;

    // last few turns (not the welcome message) give the bot context for follow-ups
    const history = messages
      .slice(1)
      .filter((m) => !m.error)
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.content }));

    setMessages((prev) => [...prev, { role: "user", content: message }]);
    setInput("");
    setLoading(true);

    try {
      const { data } = await axios.post("/api/assistant/chat", { message, history });
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: data.reply, sources: data.sources || [], grounded: data.grounded },
      ]);
    } catch (err) {
      const text =
        err.response?.data?.message || "I couldn't reach the assistant. Please try again in a moment.";
      setMessages((prev) => [...prev, { role: "assistant", content: text, error: true }]);
    } finally {
      setLoading(false);
    }
  };

  const bubble = (m) => ({
    alignSelf: m.role === "user" ? "flex-end" : "flex-start",
    maxWidth: "85%",
    padding: "8px 12px",
    borderRadius: 12,
    fontSize: 14,
    lineHeight: 1.4,
    background: m.role === "user" ? "#ff4d6d" : m.error ? "#3a1f26" : "#1f2433",
    color: "#fff",
    whiteSpace: "pre-wrap",
  });

  return (
    <>
      {open && (
        <div
          style={{
            position: "fixed", right: 20, bottom: 84, width: 340, maxWidth: "calc(100vw - 40px)",
            height: 480, maxHeight: "calc(100vh - 120px)", display: "flex", flexDirection: "column",
            background: "#151824", border: "1px solid #262b3d", borderRadius: 16,
            boxShadow: "0 12px 40px rgba(0,0,0,.5)", zIndex: 1000, overflow: "hidden",
          }}
        >
          <div style={{ padding: "12px 14px", background: "#ff4d6d", color: "#fff", fontWeight: 700, display: "flex", justifyContent: "space-between" }}>
            <span>Munchies Assistant</span>
            <button onClick={() => setOpen(false)} aria-label="Close chat"
              style={{ background: "transparent", border: 0, color: "#fff", fontSize: 18, cursor: "pointer" }}>×</button>
          </div>

          <div style={{ flex: 1, overflowY: "auto", padding: 12, display: "flex", flexDirection: "column", gap: 8 }}>
            {messages.map((m, i) => (
              <div key={i} style={{ display: "flex", flexDirection: "column" }}>
                <div style={bubble(m)}>{m.content}</div>
                {m.role === "assistant" && m.grounded && m.sources?.length > 0 && (
                  <div style={{ alignSelf: "flex-start", maxWidth: "85%", marginTop: 3, fontSize: 11, color: "#8f9bb3" }}>
                    Based on: {m.sources.slice(0, 3).map((s) => s.title).join(" · ")}
                  </div>
                )}
              </div>
            ))}

            {messages.length === 1 && !loading && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 4 }}>
                {SUGGESTIONS.map((s) => (
                  <button key={s} onClick={() => send(s)}
                    style={{ background: "#1f2433", color: "#cbd3e1", border: "1px solid #2b3145", borderRadius: 14, padding: "5px 10px", fontSize: 12, cursor: "pointer", textAlign: "left" }}>
                    {s}
                  </button>
                ))}
              </div>
            )}

            {loading && (
              <div style={{ ...bubble({ role: "assistant" }), color: "#8f9bb3" }}>Thinking… (can take a few seconds)</div>
            )}
            <div ref={bottomRef} />
          </div>

          <div style={{ display: "flex", gap: 8, padding: 10, borderTop: "1px solid #262b3d" }}>
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && send()}
              maxLength={500}
              placeholder="Ask about food, allergens, delivery…"
              style={{ flex: 1, background: "#0f121c", color: "#fff", border: "1px solid #2b3145", borderRadius: 10, padding: "8px 10px", outline: "none" }}
            />
            <button onClick={() => send()} disabled={loading || !input.trim()}
              style={{ background: "#ff4d6d", color: "#fff", border: 0, borderRadius: 10, padding: "8px 14px", fontWeight: 700, cursor: loading ? "default" : "pointer", opacity: loading || !input.trim() ? 0.6 : 1 }}>
              Send
            </button>
          </div>
        </div>
      )}

      <button
        onClick={() => setOpen((o) => !o)}
        aria-label="Open chat assistant"
        style={{
          position: "fixed", right: 20, bottom: 20, width: 56, height: 56, borderRadius: "50%",
          background: "#ff4d6d", color: "#fff", border: 0, fontSize: 24, cursor: "pointer",
          boxShadow: "0 8px 24px rgba(0,0,0,.45)", zIndex: 1000,
        }}
      >
        {open ? "×" : "💬"}
      </button>
    </>
  );
}
