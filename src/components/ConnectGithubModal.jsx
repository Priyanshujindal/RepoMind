import { useState } from 'react';
import { motion } from 'framer-motion';
import { signInWithPopup, GithubAuthProvider } from 'firebase/auth';
import { auth, githubProvider } from '../firebase/config';
import { saveGithubPat } from '../services/api';

export default function ConnectGithubModal({ onClose, onSuccess }) {
  const [patInput, setPatInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [activeTab, setActiveTab] = useState('pat'); // 'pat' or 'oauth'

  async function handleConnectOAuth() {
    setLoading(true);
    setError('');

    try {
      const result = await signInWithPopup(auth, githubProvider);
      const credential = GithubAuthProvider.credentialFromResult(result);
      const token = credential?.accessToken;
      if (!token) {
        throw new Error('No GitHub access token returned from authentication.');
      }
      await saveGithubPat(token);
      onSuccess();
      onClose();
    } catch (err) {
      console.warn('GitHub OAuth connection failed:', err);
      if (err.code === 'auth/popup-blocked') {
        setError('Popup blocked. Please check your browser settings or switch to the "Personal Access Token" tab and paste your GitHub token.');
        setActiveTab('pat');
      } else {
        setError(err.message || 'GitHub connection was cancelled or failed.');
      }
    } finally {
      setLoading(false);
    }
  }

  async function handleSavePat(e) {
    e.preventDefault();
    if (!patInput.trim()) return;

    setLoading(true);
    setError('');
    try {
      await saveGithubPat(patInput.trim());
      onSuccess();
      onClose();
    } catch (err) {
      setError(err.message || 'Invalid GitHub token.');
    } finally {
      setLoading(false);
    }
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
        className="modal-content connect-modal"
        onClick={(e) => e.stopPropagation()}
        initial={{ opacity: 0, scale: 0.96, y: 12 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
      >
        <div className="code-modal-header">
          <div className="code-modal-title">
            <span className="file-icon">🔒</span>
            <h3>Connect GitHub for Private Repositories</h3>
          </div>
          <button className="modal-close-btn" onClick={onClose}>✕</button>
        </div>

        <div className="modal-body-padding">
          <p className="text-secondary text-sm mb-4">
            Connect your GitHub account or provide a Personal Access Token (PAT) with <code>repo</code> scope to allow RepoMind to clone and analyze your private repositories.
          </p>

          <div className="connect-tabs">
            <button
              className={`connect-tab ${activeTab === 'pat' ? 'active' : ''}`}
              onClick={() => setActiveTab('pat')}
            >
              🔑 Personal Access Token (Recommended)
            </button>
            <button
              className={`connect-tab ${activeTab === 'oauth' ? 'active' : ''}`}
              onClick={() => setActiveTab('oauth')}
            >
              🌐 GitHub OAuth
            </button>
          </div>

          {error && <div className="auth-error text-sm mb-3">{error}</div>}

          {activeTab === 'pat' ? (
            <form onSubmit={handleSavePat} className="pat-form">
              <label className="input-label">GitHub Personal Access Token (PAT)</label>
              <input
                type="password"
                className="repo-input pat-input"
                placeholder="ghp_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
                value={patInput}
                onChange={(e) => setPatInput(e.target.value)}
                disabled={loading}
                required
              />
              <p className="text-xs text-muted mt-2">
                Need a token? <a href="https://github.com/settings/tokens/new?scopes=repo&description=RepoMind" target="_blank" rel="noopener noreferrer">Generate a PAT on GitHub</a> with <code>repo</code> scope selected.
              </p>

              <div className="modal-actions-footer mt-4">
                <button type="button" className="btn btn-secondary" onClick={onClose} disabled={loading}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={loading || !patInput.trim()}>
                  {loading ? 'Validating Token...' : 'Save & Connect'}
                </button>
              </div>
            </form>
          ) : (
            <div className="oauth-connect-section">
              <p className="text-sm text-secondary mb-4">
                Authorize RepoMind using official GitHub OAuth permissions.
              </p>
              <div className="modal-actions-footer">
                <button type="button" className="btn btn-secondary" onClick={onClose} disabled={loading}>
                  Cancel
                </button>
                <button type="button" className="btn btn-github" onClick={handleConnectOAuth} disabled={loading}>
                  <svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor">
                    <path d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.531 1.032 1.531 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0 1 12 6.844a9.59 9.59 0 0 1 2.504.337c1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.02 10.02 0 0 0 22 12.017C22 6.484 17.522 2 12 2Z" />
                  </svg>
                  <span>{loading ? 'Connecting...' : 'Authorize via GitHub OAuth'}</span>
                </button>
              </div>
            </div>
          )}
        </div>
      </motion.div>
    </motion.div>
  );
}
