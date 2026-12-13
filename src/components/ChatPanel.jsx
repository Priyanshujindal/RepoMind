import { useState, useRef, useEffect } from 'react';
import { sendChatMessage } from '../services/api';
import { IconSparkles } from './Icons';

const STARTER_QUESTIONS = [
  'What does the main entry point do?',
  'Explain the overall architecture',
  'Are there any security risks or anti-patterns?',
  'How do the key modules connect?',
];

function renderInlineMarkdown(text) {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code key={idx} className="chat-inline-code">
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    return part;
  });
}

function FormattedAnswer({ text }) {
  const segments = (text || '').split(/(```[\s\S]*?```)/g);
  return (
    <div className="chat-message-text">
      {segments.map((seg, i) => {
        if (seg.startsWith('```') && seg.endsWith('```')) {
          const inner = seg.slice(3, -3).replace(/^[a-zA-Z0-9_-]+\n/, '');
          return (
            <pre key={i} className="chat-code-block">
              <code>{inner}</code>
            </pre>
          );
        }
        return <span key={i}>{renderInlineMarkdown(seg)}</span>;
      })}
    </div>
  );
}

export default function ChatPanel({ jobId, repoContext = null, onSelectSource }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [copiedIdx, setCopiedIdx] = useState(null);
  const listRef = useRef(null);

  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [messages, sending]);

  async function askQuestion(questionText) {
    const question = questionText.trim();
    if (!question || sending) return;

    setMessages((prev) => [...prev, { role: 'user', text: question }]);
    setInput('');
    setSending(true);
    setError('');

    try {
      const { answer, sources } = await sendChatMessage(jobId, question, repoContext);
      setMessages((prev) => [...prev, { role: 'assistant', text: answer, sources: sources || [] }]);
    } catch (err) {
      setError(err.message || 'Failed to get a response.');
    } finally {
      setSending(false);
    }
  }

  function handleSubmit(e) {
    e.preventDefault();
    askQuestion(input);
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      askQuestion(input);
    }
  }

  function handleCopy(text, idx) {
    navigator.clipboard.writeText(text || '');
    setCopiedIdx(idx);
    setTimeout(() => setCopiedIdx(null), 1800);
  }

  return (
    <div className="chat-panel">
      {messages.length > 0 && (
        <div className="chat-topbar">
          <span className="chat-topbar-meta">
            {messages.length} {messages.length === 1 ? 'message' : 'messages'}
          </span>
          <button
            type="button"
            className="chat-clear-btn"
            onClick={() => {
              setMessages([]);
              setError('');
            }}
            disabled={sending}
          >
            Clear chat
          </button>
        </div>
      )}

      <div className="chat-messages" ref={listRef}>
        {messages.length === 0 && (
          <div>
            <p className="text-secondary text-sm">
              Ask about this repository or pick a starter prompt:
            </p>
            <div className="chat-suggestions">
              {STARTER_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  className="chat-suggestion-chip"
                  onClick={() => askQuestion(q)}
                  disabled={sending}
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg, i) => (
          <div key={i} className={`chat-message chat-message-${msg.role}`}>
            <div className="chat-message-head">
              <span className="chat-role-label">
                {msg.role === 'user' ? 'You' : 'RepoMind AI'}
              </span>
              {msg.role === 'assistant' && (
                <button
                  type="button"
                  className="chat-copy-btn"
                  onClick={() => handleCopy(msg.text, i)}
                >
                  {copiedIdx === i ? '✓ Copied' : 'Copy'}
                </button>
              )}
            </div>

            {msg.role === 'assistant' ? (
              <FormattedAnswer text={msg.text} />
            ) : (
              <p className="chat-message-text">{msg.text}</p>
            )}

            {msg.sources?.length > 0 && (
              <div className="chat-sources">
                {msg.sources.map((src, j) => (
                  <button
                    key={j}
                    type="button"
                    className="chat-source-chip"
                    title={`Open ${src.path}${src.chunk_type ? ` (${src.chunk_type})` : ''}`}
                    onClick={() => onSelectSource?.(src.path)}
                  >
                    📄 {src.path}
                  </button>
                ))}
              </div>
            )}
          </div>
        ))}

        {sending && (
          <div className="chat-message chat-message-assistant">
            <div className="chat-message-head">
              <span className="chat-role-label">RepoMind AI</span>
            </div>
            <div className="chat-typing-dots" aria-label="Thinking">
              <span />
              <span />
              <span />
            </div>
          </div>
        )}
      </div>

      {error && <p className="graph-detail-error">{error}</p>}

      <form className="chat-input-form" onSubmit={handleSubmit}>
        <textarea
          rows={1}
          className="chat-textarea"
          placeholder="Ask a question about this codebase... (Enter to send, Shift+Enter for newline)"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={sending}
        />
        <button type="submit" className="btn btn-primary chat-send-btn" disabled={sending || !input.trim()}>
          {sending ? <div className="btn-spinner" /> : <IconSparkles />}
          <span>{sending ? 'Thinking...' : 'Ask'}</span>
        </button>
      </form>
    </div>
  );
}
