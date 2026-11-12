import { useRef, useState } from 'react'
import './App.css'

const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:5000";

function App() {
  const [input, setInput] = useState("");
  const [message, setMessage] = useState("Hello human! What's on your mind today?");
  const [sending, setSending] = useState(false);
  const inputRef = useRef(null);

  async function sendMessage(event) {
    event.preventDefault();
    const user_input = input.trim();

    if (!user_input || sending) {
      return;
    }

    setInput("");
    setMessage("Answering, please wait...");
    setSending(true);

    try {
      const response = await fetch(`${API_URL}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: user_input }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || `Request failed (${response.status})`);
      }
      if (typeof data.reply !== "string" || !data.reply.trim()) {
        throw new Error("The backend returned an empty reply.");
      }

      setMessage(data.reply);
    } catch (err) {
      setMessage(err.message || "Error! Something went wrong. Check that the backend is running.");
    } finally {
      setSending(false);
      inputRef.current?.focus();
    }
  }

  return (
    <>
      <section id="center">
        <div>
          <h1>Type a Message</h1>
        </div>
        <form className="form" onSubmit={sendMessage}>
            <textarea
              ref={inputRef}
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  sendMessage(event);
                }
              }}
              placeholder="Write a message…"
              rows={3}
              maxLength={4000}
              disabled={sending}
              aria-label="Message"
            />
            <button type="submit" disabled={sending || !input.trim()} aria-label="Send message">
              {sending ? <span>...</span> : <span>Send</span>}
            </button>
          </form>

        <h1>Reply</h1>
        <div className="message-text">{message}</div>
      </section>
    </>
  )
}

export default App
