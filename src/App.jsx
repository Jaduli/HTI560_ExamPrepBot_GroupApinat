import { useRef, useState } from 'react'
import './App.css'

const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:5000";

function App() {
  const [input, setInput] = useState("");
  const [message, setMessage] = useState("Hello human! What's on your mind today?");
  const [messageHistory, setMessageHistory] = useState([]);
  const [sending, setSending] = useState(false);
  const [pdfFile, setPdfFile] = useState(null);
  const [pdfText, setPdfText] = useState(null);
  const inputRef = useRef(null);
  const pdfInputRef = useRef(null);

  async function sendMessage(event) {
    event.preventDefault();
    const userInput = input.trim();
    const submittedMessage = userInput || "Summarize the attached PDF.";
    const attachedPdf = pdfFile;

    if ((!userInput && !attachedPdf) || sending) {
      return;
    }

    setInput("");
    setMessage("Answering, please wait...");
    setSending(true);

    try {
      const formData = new FormData();
      formData.append("message", submittedMessage);
      if (attachedPdf) {
        formData.append("pdf_file", attachedPdf);
      }
      else if (pdfText) {
        // Add existing pdf as context
        formData.append("pdf_text", pdfText);
      }
      // Use 20 latest messages in history
      formData.append("message_history", JSON.stringify(messageHistory.slice(-20)));

      const response = await fetch(`${API_URL}/api/chat`, {
        method: "POST",
        body: formData,
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || `Request failed (${response.status})`);
      }
      if (typeof data.reply !== "string" || !data.reply.trim()) {
        throw new Error("The backend returned an empty reply.");
      }

      setMessage("");
      setMessageHistory((previous) => [
        ...previous,
        { role: "user", content: submittedMessage },
        { role: "assistant", content: data.reply },
      ]);
      if (attachedPdf) {
        setPdfFile(null);
        pdfInputRef.current.value = "";

        if (data.extracted_pdf_text) {
          // Update pdf with extracted content
          setPdfText(data.extracted_pdf_text)
        }
      }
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
            <input
              ref={pdfInputRef}
              type="file"
              accept="application/pdf,.pdf"
              onChange={(event) => setPdfFile(event.target.files?.[0] || null)}
              disabled={sending}
              aria-label="Attach PDF"
            />
            <button
              type="submit"
              disabled={sending || (!input.trim() && !pdfFile)}
              aria-label="Send message"
            >
              {sending ? <span>...</span> : <span>Send</span>}
            </button>
          </form>

        <h1>Conversation</h1>
        <div className="message-text" aria-live="polite">
          {messageHistory.length === 0 && message && (
            <p><strong>Assistant:</strong> {message}</p>
          )}
          {messageHistory.map((item, index) => (
            <p key={`${item.role}-${index}`}>
              <strong>{item.role === "user" ? "You" : "Assistant"}:</strong> {item.content}
            </p>
          ))}
          {messageHistory.length > 0 && message && (
            <p role={sending ? "status" : "alert"}>{message}</p>
          )}
        </div>
      </section>
    </>
  )
}

export default App
