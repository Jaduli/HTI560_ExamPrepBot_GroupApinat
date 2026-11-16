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
  const [quiz, setQuiz] = useState(null);
  const inputRef = useRef(null);
  const pdfInputRef = useRef(null);

  async function sendMessage(event, userAction = "") {
    event.preventDefault();
    const userInput = input.trim();

    const requestHasPdf = Boolean(pdfFile || pdfText);

    if (sending) {
      return;
    }
    if (userAction === "generate_multiple_choice" && !requestHasPdf) {
      return;
    }
    if (!userInput && !requestHasPdf) {
      return;
    }

    const submittedMessage = userAction === "generate_multiple_choice"
      ? userInput || "Generate a multiple-choice question based only on the PDF."
      : userAction === "check_multiple_choice"
        ? userInput
        : userInput || "Summarize the attached PDF.";

    setMessage("Answering, please wait...");
    setSending(true);

    try {
      const formData = new FormData();
      formData.append("message", submittedMessage);
      formData.append("user_action", userAction);
      if (pdfFile) {
        formData.append("pdf_file", pdfFile);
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
      setInput("");
      
      if (userAction === "generate_multiple_choice") {
        if (!data.reply?.question || !data.reply?.options) {
          throw new Error("The backend returned an invalid question.");
        }

        const optionsText = Object.entries(data.reply.options)
          .map(([label, option]) => `${label}) ${option}`)
          .join("\n");
        setMessageHistory((previous) => [
          ...previous,
          { role: "user", content: submittedMessage },
          {
            role: "assistant",
            content: `${data.reply.question}\n${optionsText}`,
            kind: "multiple_choice_question",
            question: data.reply.question,
            options: data.reply.options,
          },
        ]);
        setQuiz(data.reply);
        setMessage("");
      }
      else {
        if (typeof data.reply !== "string" || !data.reply.trim()) {
          throw new Error("The backend returned an empty reply.");
        }

        setMessageHistory((previous) => [
          ...previous,
          { role: "user", content: submittedMessage },
          { role: "assistant", content: data.reply },
        ]);
        setQuiz(null);
        setMessage("");
      }

      if (pdfFile) {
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
            <button
              type="button"
              onClick={(event) => sendMessage(event, "generate_multiple_choice")}
              disabled={sending || (!pdfFile && !pdfText)}
            >
              Generate question
            </button>
          </form>

        <h1>Conversation</h1>
        <div className="message-text" aria-live="polite">
          {messageHistory.length === 0 && message && (
            <p><strong>Assistant:</strong> {message}</p>
          )}
          {messageHistory.map((item, index) => (
            item.kind === "multiple_choice_question" ? (
              <div key={`${item.role}-${index}`}>
                <strong>Assistant:</strong>
                <p>{item.question}</p>
                <ul>
                  {Object.entries(item.options).map(([label, option]) => (
                    <li key={label}><strong>{label}:</strong> {option}</li>
                  ))}
                </ul>
              </div>
            ) : (
              <p key={`${item.role}-${index}`}>
                <strong>{item.role === "user" ? "You" : "Assistant"}:</strong> {item.content}
              </p>
            )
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
