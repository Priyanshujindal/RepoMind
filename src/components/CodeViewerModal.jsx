import { useState } from 'react';
import { motion } from 'framer-motion';

export default function CodeViewerModal({ file, owner, repo, onClose }) {
  const [copied, setCopied] = useState(false);

  if (!file) return null;

  const lines = (file.content || '').split('\n');
  const githubUrl = file.github_url || `https://github.com/${owner}/${repo}/blob/main/${file.path}`;

  function handleCopy() {
    navigator.clipboard.writeText(file.content || '');
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <motion.div
      className="modal-backdrop"
      onClick={onClose}
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
    >
      <motion.div
        className="modal-content code-modal"
        onClick={(e) => e.stopPropagation()}
        initial={{ opacity: 0, scale: 0.96, y: 12 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
      >
        <div className="code-modal-header">
          <div className="code-modal-title">
            <span className="file-icon">📄</span>
            <code className="code-path">{file.path}</code>
            <span className="file-meta-tag">{lines.length} lines</span>
          </div>

          <div className="code-modal-actions">
            <a 
              href={githubUrl} 
              target="_blank" 
              rel="noopener noreferrer"
              className="btn btn-sm btn-github"
            >
              <svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor">
                <path d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.531 1.032 1.531 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0 1 12 6.844a9.59 9.59 0 0 1 2.504.337c1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.02 10.02 0 0 0 22 12.017C22 6.484 17.522 2 12 2Z" />
              </svg>
              View on GitHub
            </a>
            
            <button className="btn btn-sm btn-secondary" onClick={handleCopy}>
              {copied ? '✓ Copied' : 'Copy Code'}
            </button>

            <button className="modal-close-btn" onClick={onClose}>✕</button>
          </div>
        </div>

        <div className="code-viewer-body font-mono">
          {file.content ? (
            <table className="code-table">
              <tbody>
                {lines.map((line, idx) => (
                  <tr key={idx} className="code-line-row">
                    <td className="line-num">{idx + 1}</td>
                    <td className="line-code">{line || ' '}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="empty-tree" style={{ padding: 'var(--space-xl)', textAlign: 'center', color: 'var(--text-secondary)' }}>
              <p>📄 <strong>{file.path}</strong></p>
              <p style={{ marginTop: 'var(--space-sm)', fontSize: '0.9rem' }}>
                Full file contents are not stored in history to keep the database lightweight.
              </p>
              <p style={{ color: 'var(--accent)', marginTop: 'var(--space-md)', fontWeight: 600 }}>
                Click "Run Live Analysis" on the dashboard to view full source code.
              </p>
            </div>
          )}
        </div>
      </motion.div>
    </motion.div>
  );
}
