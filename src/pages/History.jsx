import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { getHistory, deleteAnalysis } from '../services/history';
import Logo from '../components/Logo';
import SEO from '../components/SEO';
import {
  IconLayers,
  IconClock,
  IconFolder,
  IconSearch,
  IconClose,
} from '../components/Icons';

export default function History() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [historyItems, setHistoryItems] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [sortBy, setSortBy] = useState('newest');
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

  function handleRunLive(item, e) {
    e.stopPropagation();
    const url = item.repoUrl || `https://github.com/${item.owner}/${item.repo}`;
    navigate('/dashboard', { state: { autoAnalyzeUrl: url } });
  }

  function getTimestampMs(timestamp) {
    if (!timestamp) return 0;
    const date = timestamp.toDate ? timestamp.toDate() : new Date(timestamp);
    return date.getTime() || 0;
  }

  const stats = useMemo(() => {
    const totalFiles = historyItems.reduce((acc, item) => acc + (Number(item.filesAnalyzed) || 0), 0);
    const techSet = new Set();
    historyItems.forEach((item) => (item.techStack || []).forEach((t) => techSet.add(t)));
    return {
      totalRepos: historyItems.length,
      totalFiles,
      uniqueTechs: techSet.size,
    };
  }, [historyItems]);

  const filteredItems = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const filtered = q
      ? historyItems.filter((item) => {
          const full = `${item.owner}/${item.repo}`.toLowerCase();
          const stack = (item.techStack || []).join(' ').toLowerCase();
          const motive = (item.motive || '').toLowerCase();
          return full.includes(q) || stack.includes(q) || motive.includes(q);
        })
      : [...historyItems];

    filtered.sort((a, b) => {
      if (sortBy === 'oldest') return getTimestampMs(a.analyzedAt) - getTimestampMs(b.analyzedAt);
      if (sortBy === 'files') return (Number(b.filesAnalyzed) || 0) - (Number(a.filesAnalyzed) || 0);
      if (sortBy === 'name') return `${a.owner}/${a.repo}`.localeCompare(`${b.owner}/${b.repo}`);
      return getTimestampMs(b.analyzedAt) - getTimestampMs(a.analyzedAt);
    });

    return filtered;
  }, [historyItems, searchQuery, sortBy]);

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
        <div style={{ cursor: 'pointer' }} onClick={() => navigate('/dashboard')}>
          <Logo size="sm" />
        </div>
        <div className="dashboard-user">
          <button className="nav-pill" onClick={() => navigate('/dashboard')}>
            Dashboard
          </button>
          <button className="nav-pill active" onClick={() => navigate('/history')}>
            History
          </button>
          <button className="nav-pill" onClick={() => navigate('/about')}>
            About
          </button>
        </div>
      </nav>

      <div className="dashboard-content">
        <div className="dashboard-main history-page">
          <div className="history-toolbar">
            <div className="repo-input-header" style={{ textAlign: 'left', marginBottom: 0 }}>
              <h1>Analysis History</h1>
              <p>Access your previously analyzed repositories and view their results instantly</p>
            </div>
            {historyItems.length > 0 && (
              <div className="history-controls">
                <div className="history-search-wrap">
                  <IconSearch size={14} className="history-search-icon" />
                  <input
                    type="text"
                    className="history-search-input"
                    placeholder="Filter by repo or tech..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    aria-label="Filter analysis history"
                  />
                  {searchQuery && (
                    <button
                      type="button"
                      className="history-search-clear"
                      onClick={() => setSearchQuery('')}
                      aria-label="Clear filter"
                    >
                      <IconClose size={13} />
                    </button>
                  )}
                </div>
                <select
                  className="history-sort-select"
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value)}
                  aria-label="Sort analysis history"
                >
                  <option value="newest">Newest first</option>
                  <option value="oldest">Oldest first</option>
                  <option value="files">Most files</option>
                  <option value="name">Name (A–Z)</option>
                </select>
              </div>
            )}
          </div>

          {!loading && !error && historyItems.length > 0 && (
            <div className="summary-stats-grid" style={{ marginBottom: 'var(--space-lg)' }}>
              <div className="summary-stat-card">
                <span className="summary-stat-label">Saved Analyses</span>
                <span className="summary-stat-value">{stats.totalRepos}</span>
              </div>
              <div className="summary-stat-card">
                <span className="summary-stat-label">Files Mapped</span>
                <span className="summary-stat-value">{stats.totalFiles.toLocaleString()}</span>
              </div>
              <div className="summary-stat-card">
                <span className="summary-stat-label">Technologies</span>
                <span className="summary-stat-value">{stats.uniqueTechs}</span>
              </div>
            </div>
          )}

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
          ) : filteredItems.length === 0 ? (
            <div className="repo-status-card repo-empty-history">
              <div className="repo-private-icon"><IconSearch size={24} /></div>
              <h2>No matching repositories</h2>
              <p>No saved analyses match &ldquo;{searchQuery}&rdquo;.</p>
              <button className="btn btn-secondary mt-3" onClick={() => setSearchQuery('')}>
                Clear Filter
              </button>
            </div>
          ) : (
            <div className="history-grid">
              {filteredItems.map((item) => (
                <div
                  key={item.id}
                  className="history-card"
                  onClick={() => handleView(item)}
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
                    <div className="history-card-actions">
                      <button
                        type="button"
                        className="history-live-btn"
                        onClick={(e) => handleRunLive(item, e)}
                        title="Re-run live analysis"
                      >
                        Run Live
                      </button>
                      <span className="history-action-text">View &rarr;</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
    </>
  );
}
