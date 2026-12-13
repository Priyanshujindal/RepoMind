import { useState, useRef, useEffect } from 'react';
import { sendChatMessage } from '../services/api';
import { IconSparkles } from './Icons';

export default function ChatPanel({ jobId }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const listRef = useRef(null);

  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [messages, sending]);

  async function handleSubmit(e) {
    e.preventDefault();
    const question = input.trim();
    if (!question || sending) return;

    setMessages((prev) => [...prev, { role: 'user', text: question }]);
    setInput('');
    setSending(true);
    setError('');

    try {
      const { answer, sources } = await sendChatMessage(jobId, question);
      setMessages((prev) => [...prev, { role: 'assistant', text: answer, sources: sources || [] }]);
    } catch (err) {
      setError(err.message || 'Failed to get a response.');
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="chat-panel">
      <div className="chat-messages" ref={listRef}>
        {messages.length === 0 && (
          <p className="text-secondary text-sm">
            Ask about this repository — e.g. "what does the main entry point do" or "how would you improve this architecture".
          </p>
        )}

        {messages.map((msg, i) => (
          <div key={i} className={`chat-message chat-message-${msg.role}`}>
            <p className="chat-message-text">{msg.text}</p>
            {msg.sources?.length > 0 && (
              <div className="chat-sources">
                {msg.sources.map((src, j) => (
                  <span key={j} className="chat-source-chip" title={src.chunk_type}>
                    {src.path}
                  </span>
                ))}
              </div>
            )}
          </div>
        ))}

        {sending && <p className="text-secondary text-sm chat-thinking">Thinking...</p>}
      </div>

      {error && <p className="graph-detail-error">{error}</p>}

      <form className="chat-input-form" onSubmit={handleSubmit}>
        <input
          type="text"
          className="chat-input"
          placeholder="Ask a question about this codebase..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={sending}
        />
        <button type="submit" className="btn btn-primary chat-send-btn" disabled={sending || !input.trim()}>
          <IconSparkles /> Ask
        </button>
      </form>
    </div>
  );
}
