import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { useAuth } from '../contexts/AuthContext';
import { getHistory, deleteAnalysis } from '../services/history';
import Logo from '../components/Logo';
import SEO from '../components/SEO';
import {
  IconLayers,
  IconClock,
  IconFolder,
  IconDoor,
  IconSparkles,
  IconLock,
  IconAlert,
  IconTree,
  IconGitBranch,
} from '../components/Icons';

export default function History() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [historyItems, setHistoryItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!user) return;
    setLoading(true);
    getHistory(user.uid)
      .then((items) => {
        setHistoryItems(items);
        setLoading(false);
      })
      .catch((err) => {
        console.error(err);
        setError(`Failed to load analysis history: ${err.message}`);
        setLoading(false);
      });
  }, [user]);

  async function handleDelete(docId, e) {
    e.stopPropagation();
    if (!window.confirm('Are you sure you want to delete this history entry?')) return;
    try {
      await deleteAnalysis(user.uid, docId);
      setHistoryItems((prev) => prev.filter((item) => item.id !== docId));
    } catch (err) {
      console.error(err);
      alert('Failed to delete history item.');
    }
  }

  function handleView(item) {
    // Navigate back to Dashboard with state containing the cached summary
    navigate('/dashboard', { state: { cachedSummary: item } });
  }

  function formatDate(timestamp) {
    if (!timestamp) return 'Just now';
    const date = timestamp.toDate ? timestamp.toDate() : new Date(timestamp);
    return date.toLocaleDateString(undefined, {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  }

  return (
    <>
      <SEO 
        title="History"
        description="View your past repository analyses and research history with RepoMind's AI-powered code intelligence platform."
        path="/history"
      />
      <div className="dashboard">
      <nav className="dashboard-nav">
        <Logo size="sm" />
        <div className="nav-links" style={{ display: 'flex', gap: 'var(--space-md)', alignItems: 'center' }}>
          <button className="btn btn-secondary btn-sm" onClick={() => navigate('/about')}>
            About
          </button>
          <button className="btn btn-secondary btn-sm" onClick={() => navigate('/dashboard')}>
            Back to Dashboard
          </button>
        </div>
      </nav>

      <div className="dashboard-content">
        <div className="dashboard-main history-page">
          <div className="repo-input-header" style={{ marginBottom: 'var(--space-xl)' }}>
            <h1>Analysis History</h1>
            <p>Access your previously analyzed repositories and view their results instantly</p>
          </div>

          {loading ? (
            <div className="history-grid">
              {[1, 2, 3].map((n) => (
                <div key={n} className="history-card skeleton-card">
                  <div className="skeleton-line title" />
                  <div className="skeleton-line subtitle" />
                  <div className="skeleton-line text" />
                  <div className="skeleton-line footer" />
                </div>
              ))}
            </div>
          ) : error ? (
            <div className="repo-status-card repo-error">
              <div className="repo-error-icon">!</div>
              <h2>Error Loading History</h2>
              <p>{error}</p>
            </div>
          ) : historyItems.length === 0 ? (
            <div className="repo-status-card repo-empty-history">
              <div className="repo-private-icon"><IconLayers /></div>
              <h2>No analysis history yet</h2>
              <p>Repositories you analyze will appear here for quick access later.</p>
              <button className="btn btn-primary mt-3" onClick={() => navigate('/dashboard')}>
                Analyze a Repository
              </button>
            </div>
          ) : (
            <div className="history-grid">
              {historyItems.map((item, i) => (
                <motion.div
                  key={item.id}
                  className="history-card"
                  onClick={() => handleView(item)}
                  initial={{ opacity: 0, y: 16 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.4, delay: Math.min(i, 8) * 0.05, ease: [0.16, 1, 0.3, 1] }}
                  whileHover={{ y: -3 }}
                >
                  <div className="history-card-header">
                    <div className="history-card-repo">
                      <span className="history-repo-owner">{item.owner}</span>
                      <span className="history-repo-divider">/</span>
                      <span className="history-repo-name">{item.repo}</span>
                    </div>
                    <button
                      className="btn-delete-history"
                      onClick={(e) => handleDelete(item.id, e)}
                      title="Delete from history"
                    >
                      &times;
                    </button>
                  </div>

                  <p className="history-card-motive">
                    {item.motive || 'No motive description available.'}
                  </p>

                  <div className="history-card-stats">
                    <span className="history-stat">
                      <IconFolder /> {item.filesAnalyzed} files
                    </span>
                    {item.architecture && (
                      <span className="history-stat">
                        <IconGitBranch /> {item.architecture}
                      </span>
                    )}
                  </div>

                  {item.techStack && item.techStack.length > 0 && (
                    <div className="history-tech-tags">
                      {item.techStack.slice(0, 4).map((tech, idx) => (
                        <span key={idx} className="tech-tag">{tech}</span>
                      ))}
                      {item.techStack.length > 4 && (
                        <span className="tech-tag tech-tag-more">+{item.techStack.length - 4}</span>
                      )}
                    </div>
                  )}

                  <div className="history-card-footer">
                    <span className="history-timestamp">
                      <IconClock /> {formatDate(item.analyzedAt)}
                    </span>
                    <span className="history-action-text">View Summary &rarr;</span>
                  </div>
                </motion.div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
    </>
  );
}
