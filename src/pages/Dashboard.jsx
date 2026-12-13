import { useState, useCallback, useEffect } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { useNavigate, useLocation } from 'react-router-dom';
import { summarizeRepo, getRepoBranches, analyzeDiff, connectGithub, checkGithubStatus } from '../services/api';
import { saveAnalysis } from '../services/history';
import { exportAsMarkdown, exportAsJson, exportAsPdf } from '../utils/exportReport';
import FileExplorer from '../components/FileExplorer';
import GraphExplorer from '../components/GraphExplorer';
import ChatPanel from '../components/ChatPanel';
import CodeViewerModal from '../components/CodeViewerModal';
import ConnectGithubModal from '../components/ConnectGithubModal';
import Logo from '../components/Logo';
import SEO from '../components/SEO';
import {
  IconLayers,
  IconCode,
  IconFolder,
  IconDoor,
  IconSparkles,
  IconTree,
  IconLock,
  IconAlert,
  IconGitBranch,
} from "../components/Icons";

export default function Dashboard() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [repoUrl, setRepoUrl] = useState('');
  const [branches, setBranches] = useState([]);
  const [selectedBranch, setSelectedBranch] = useState('');
  const [branchesLoading, setBranchesLoading] = useState(false);
  const [status, setStatus] = useState('idle');
  const [summary, setSummary] = useState(null);
  const [diffResult, setDiffResult] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');
  const [loadingMsg, setLoadingMsg] = useState('');
  const [githubConnected, setGithubConnected] = useState(false);
  const [githubUsername, setGithubUsername] = useState('');
  const [selectedFile, setSelectedFile] = useState(null);
  const [isHistoryMode, setIsHistoryMode] = useState(false);
  const [showConnectModal, setShowConnectModal] = useState(false);

  function refreshGithubStatus() {
    checkGithubStatus()
      .then((data) => {
        setGithubConnected(data.connected);
        setGithubUsername(data.github_username || '');
      })
      .catch(() => { });
  }

  function handleConnectGithubSuccess() {
    refreshGithubStatus();
    if (repoUrl.trim()) {
      handleAnalyze();
    }
  }

  function handleSelectFileByPath(pathStr) {
    if (!summary?.all_files) return;
    const match = summary.all_files.find((f) => f.path === pathStr);
    if (match) {
      setSelectedFile(match);
    } else {
      setSelectedFile({
        path: pathStr,
        content: '// Source content preview unavailable',
        size: 0,
      });
    }
  }

  const location = useLocation();

  useEffect(() => {
    checkGithubStatus()
      .then((data) => {
        setGithubConnected(data.connected);
        setGithubUsername(data.github_username || '');
      })
      .catch(() => { });

    // Check if redirected from History page with a cached summary
    if (location.state?.cachedSummary) {
      const cached = location.state.cachedSummary;
      setRepoUrl(cached.repoUrl || '');
      setIsHistoryMode(true);

      // Map database field names to local state structure (snake_case mappings)
      const mappedSummary = {
        owner: cached.owner,
        repo: cached.repo,
        repoUrl: cached.repoUrl,
        tech_stack: cached.techStack || [],
        files_analyzed: cached.filesAnalyzed || 0,
        architecture: cached.architecture || '',
        motive: cached.motive || '',
        narrative: cached.narrative || '',
        key_files: cached.keyFiles || [],
        entry_points: cached.entryPoints || [],
        notable_patterns: cached.notablePatterns || [],
        potential_issues: cached.potentialIssues || [],
        security: cached.security || null,
        file_tree: cached.fileTree || [],
        structure: cached.structure || '',
        job_id: cached.jobId || '',
        branch: cached.branch || '',
      };

      setSummary(mappedSummary);
      setStatus('success');

      // Clear location state to prevent loop on refresh
      window.history.replaceState({}, document.title);
    }
  }, [location.state]);

  async function handleLogout() {
    await logout();
    navigate('/login');
  }

  useEffect(() => {
    const trimmed = repoUrl.trim();
    const isDiffUrl = /github\.com\/[^/]+\/[^/]+\/(pull\/\d+|commit\/[0-9a-f]{7,40})/i.test(trimmed);
    if (isDiffUrl || !/github\.com\/[^/]+\/[^/]+/i.test(trimmed)) {
      setBranches([]);
      setSelectedBranch('');
      return;
    }

    let cancelled = false;
    setBranchesLoading(true);
    const timer = setTimeout(async () => {
      try {
        const data = await getRepoBranches(trimmed);
        if (cancelled) return;
        const list = data?.branches || [];
        setBranches(list);
        setSelectedBranch((prev) => (prev && list.includes(prev) ? prev : data?.default_branch || list[0] || ''));
      } catch {
        if (!cancelled) {
          setBranches([]);
          setSelectedBranch('');
        }
      } finally {
        if (!cancelled) setBranchesLoading(false);
      }
    }, 150);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [repoUrl]);

  // Ensure branches are populated when viewing a summary (e.g. from History or fast Analyze click)
  useEffect(() => {
    if (status !== 'success' || !summary) return;
    const summaryUrl = summary.repoUrl || (summary.owner && summary.repo ? `https://github.com/${summary.owner}/${summary.repo}` : '');
    if (!summaryUrl || branches.length > 0) return;

    let cancelled = false;
    setBranchesLoading(true);
    getRepoBranches(summaryUrl)
      .then((data) => {
        if (cancelled) return;
        const list = data?.branches || [];
        setBranches(list);
        setSelectedBranch(summary.branch || data?.default_branch || list[0] || '');
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setBranchesLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [status, summary, branches.length]);

  const handleAnalyze = useCallback(async (urlOverride, branchOverride) => {
    const url = urlOverride || repoUrl;
    if (!url.trim()) return;
    const branchToUse = branchOverride !== undefined ? branchOverride : selectedBranch;
    const isDiffUrl = /github\.com\/[^/]+\/[^/]+\/(pull\/\d+|commit\/[0-9a-f]{7,40})/i.test(url);

    setStatus('loading');
    setLoadingMsg(isDiffUrl ? 'Fetching PR / Commit diff...' : 'Checking repository access...');
    setSummary(null);
    setDiffResult(null);
    setErrorMsg('');
    setIsHistoryMode(false);

    try {
      if (isDiffUrl) {
        setLoadingMsg('Analyzing diff and scanning for risks...');
        const diff = await analyzeDiff(url);
        setDiffResult(diff);
        setStatus('diff');
        return;
      }

      setLoadingMsg(
        branchToUse
          ? `Cloning and analyzing branch "${branchToUse}"...`
          : 'Cloning and analyzing repository...'
      );
      const result = await summarizeRepo(url, undefined, branchToUse || null);

      if (result.error === 'private_repo') {
        setStatus('private_repo');
        setErrorMsg(result.message);
        return;
      }

      if (result.error === 'token_error') {
        setStatus('private_repo');
        setErrorMsg(result.message);
        setGithubConnected(false);
        return;
      }

      if (result.error === 'forbidden') {
        setStatus('error');
        setErrorMsg(result.message);
        return;
      }

      setSummary(result);
      setStatus('success');

      // Save to user's Firebase history
      if (user?.uid) {
        saveAnalysis(user.uid, result, url);
      }
    } catch (err) {
      setStatus('error');
      setErrorMsg(err.message || 'Something went wrong. Please try again.');
    }
  }, [repoUrl, selectedBranch, user]);

  async function handleConnectGithub() {
    try {
      setLoadingMsg('Waiting for GitHub authorization...');
      await connectGithub();

      const data = await checkGithubStatus();
      setGithubConnected(data.connected);
      setGithubUsername(data.github_username || '');

      if (data.connected) {
        handleAnalyze();
      }
    } catch (err) {
      setErrorMsg(err.message || 'Failed to connect GitHub.');
    }
  }

  function handleSubmit(e) {
    e.preventDefault();
    handleAnalyze();
  }

  function handleNewAnalysis() {
    setRepoUrl('');
    setSummary(null);
    setStatus('idle');
    setErrorMsg('');
    setIsHistoryMode(false);
  }

  const avatarLetter = user?.displayName
    ? user.displayName.charAt(0).toUpperCase()
    : user?.email?.charAt(0).toUpperCase() || '?';

  return (
    <>
      <SEO 
        title="Dashboard"
        description="Access your RepoMind dashboard to analyze GitHub repositories, explore code relationships, and chat with your codebase using AI."
        path="/dashboard"
      />
      <div className="dashboard">
      <nav className="dashboard-nav">
        <div style={{ cursor: 'pointer' }} onClick={() => navigate('/dashboard')}>
          <Logo size="sm" />
        </div>

        <div className="dashboard-user">
          <button className="nav-pill active" onClick={() => navigate('/dashboard')}>
            Dashboard
          </button>
          <button className="nav-pill" onClick={() => navigate('/history')}>
            History
          </button>
          <button className="nav-pill" onClick={() => navigate('/about')}>
            About
          </button>
          {githubConnected ? (
            <div className="github-badge clickable-file-card" onClick={() => setShowConnectModal(true)}>
              <svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor">
                <path d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.531 1.032 1.531 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0 1 12 6.844a9.59 9.59 0 0 1 2.504.337c1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.02 10.02 0 0 0 22 12.017C22 6.484 17.522 2 12 2Z" />
              </svg>
              <span>{githubUsername || 'Connected'}</span>
            </div>
          ) : (
            <button
              className="btn btn-sm btn-github"
              onClick={() => setShowConnectModal(true)}
            >
              <svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor">
                <path d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.531 1.032 1.531 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0 1 12 6.844a9.59 9.59 0 0 1 2.504.337c1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.02 10.02 0 0 0 22 12.017C22 6.484 17.522 2 12 2Z" />
              </svg>
              <span>Connect GitHub</span>
            </button>
          )}
          <div className="dashboard-user-info">
            <div className="dashboard-user-name">{user?.displayName || 'User'}</div>
            <div className="dashboard-user-email">{user?.email}</div>
          </div>
          {user?.photoURL ? (
            <img
              src={user.photoURL}
              alt="Avatar"
              className="dashboard-avatar"
              style={{ objectFit: 'cover', padding: 0, fontSize: 0 }}
            />
          ) : (
            <div className="dashboard-avatar">{avatarLetter}</div>
          )}
          <button className="btn-logout" onClick={handleLogout} id="logout-btn">
            Sign Out
          </button>
        </div>
      </nav>

      <div className="dashboard-content">
        <div className="dashboard-main">
          {status !== 'success' && status !== 'diff' && (
            <div className="repo-input-section">
              <div className="repo-input-header">
                <h1>Analyze a repository</h1>
                <p>Paste a GitHub repository, Pull Request, or Commit URL for an instant AI breakdown</p>
              </div>
              <form onSubmit={handleSubmit} className="repo-input-form">
                <div className="repo-input-wrapper">
                  <span className="repo-input-prefix">github.com/</span>
                  <input
                    id="repo-url-input"
                    type="url"
                    className="repo-input"
                    placeholder="https://github.com/owner/repo (or /pull/123, /commit/...)"
                    value={repoUrl}
                    onChange={(e) => setRepoUrl(e.target.value)}
                    disabled={status === 'loading'}
                    required
                  />
                </div>
                {(branches.length > 0 || branchesLoading) && (
                  <div className="branch-select-wrap" title="Select branch to analyze">
                    <IconGitBranch />
                    <select
                      className="branch-select"
                      value={selectedBranch}
                      onChange={(e) => setSelectedBranch(e.target.value)}
                      disabled={status === 'loading' || branchesLoading}
                      aria-label="Select repository branch"
                    >
                      {branchesLoading ? (
                        <option value="">Loading branches...</option>
                      ) : (
                        branches.map((b) => (
                          <option key={b} value={b}>
                            {b}
                          </option>
                        ))
                      )}
                    </select>
                  </div>
                )}
                <button
                  type="submit"
                  className="btn btn-primary btn-analyze"
                  disabled={status === 'loading' || !repoUrl.trim()}
                  id="analyze-btn"
                >
                  {status === 'loading' ? (
                    <>
                      <div className="btn-spinner" />
                      <span>Analyzing...</span>
                    </>
                  ) : (
                    <span>Analyze</span>
                  )}
                </button>
              </form>
              <div className="repo-examples">
                <span className="repo-examples-label">Try:</span>
                {['expressjs/express', 'tiangolo/fastapi', 'vitejs/vite', 'facebook/react'].map((sample) => (
                  <button
                    key={sample}
                    type="button"
                    className="repo-example-chip"
                    disabled={status === 'loading'}
                    onClick={() => {
                      const url = `https://github.com/${sample}`;
                      setRepoUrl(url);
                      handleAnalyze(url, '');
                    }}
                  >
                    {sample}
                  </button>
                ))}
              </div>
            </div>
          )}

          {status === 'loading' && (
            <div className="repo-status-card repo-loading">
              <div className="repo-loading-spinner" />
              <p className="repo-loading-text">{loadingMsg}</p>
              <p className="repo-loading-sub">This may take 5–15 seconds for larger repositories</p>
            </div>
          )}

          {status === 'private_repo' && (
            <div className="repo-status-card repo-private">
              <div className="repo-private-icon"><IconLock /></div>
              <h2>This repository is private or requires authorization</h2>
              <p>Connect your GitHub account or provide a Personal Access Token (PAT) to analyze private repositories.</p>
              {errorMsg && <p className="text-secondary text-sm">{errorMsg}</p>}
              <button
                className="btn btn-github btn-connect mt-3"
                onClick={() => setShowConnectModal(true)}
                id="connect-github-btn"
              >
                <svg viewBox="0 0 24 24" aria-hidden="true" width="16" height="16" fill="currentColor">
                  <path d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.531 1.032 1.531 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0 1 12 6.844a9.59 9.59 0 0 1 2.504.337c1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.02 10.02 0 0 0 22 12.017C22 6.484 17.522 2 12 2Z" />
                </svg>
                <span>Connect GitHub Account / Token</span>
              </button>
            </div>
          )}

          {status === 'error' && (
            <div className="repo-status-card repo-error">
              <div className="repo-error-icon">!</div>
              <h2>Something went wrong</h2>
              <p>{errorMsg}</p>
              <button className="btn btn-primary" onClick={() => setStatus('idle')}>
                Try Again
              </button>
            </div>
          )}

          {status === 'diff' && diffResult && (
            <div className="repo-summary">
              <div className="repo-summary-header">
                <div>
                  <div className="repo-title-badge">
                    <IconGitBranch />
                    <span>
                      {diffResult.owner}/{diffResult.repo} · {diffResult.kind === 'pr' ? `PR #${diffResult.ref}` : diffResult.ref.slice(0, 7)}
                    </span>
                  </div>
                  <h1>{diffResult.title}</h1>
                  <p className="repo-summary-meta">
                    by <strong>{diffResult.author}</strong> · {diffResult.stats.files_changed} files changed (
                    <span className="diff-stat-add">+{diffResult.stats.additions}</span>{' '}
                    <span className="diff-stat-del">-{diffResult.stats.deletions}</span>)
                  </p>
                </div>
                <div style={{ display: 'flex', gap: 'var(--space-sm)' }}>
                  <a
                    href={diffResult.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn btn-secondary btn-sm"
                  >
                    Open on GitHub
                  </a>
                  <button
                    className="btn btn-secondary btn-new-analysis"
                    onClick={() => {
                      setDiffResult(null);
                      setStatus('idle');
                    }}
                  >
                    Analyze Another
                  </button>
                </div>
              </div>

              <div className="summary-section">
                <h2><IconSparkles /> Diff Summary</h2>
                <p className="summary-text">{diffResult.summary}</p>
              </div>

              {diffResult.risks?.length > 0 && (
                <div className="summary-section">
                  <h2><IconAlert /> Review Notes &amp; Risks</h2>
                  <ul className="patterns-list">
                    {diffResult.risks.map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                </div>
              )}

              {diffResult.secret_alerts?.length > 0 && (
                <div className="summary-section">
                  <h2><IconLock /> Secret Alerts in Diff ({diffResult.secret_alerts.length})</h2>
                  <div className="key-files-list">
                    {diffResult.secret_alerts.map((s, i) => (
                      <div key={i} className="key-file-item severity-high">
                        <code className="key-file-path">🔴 {s.path}:{s.line}</code>
                        <p className="key-file-desc">{s.kind} — <span className="font-mono">{s.matched_snippet_redacted}</span></p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="summary-section">
                <h2><IconCode /> Changed Files ({diffResult.files?.length || 0})</h2>
                <div className="key-files-list">
                  {(diffResult.files || []).map((f, i) => (
                    <details key={i} className="security-detail-group">
                      <summary>
                        <span className="font-mono">{f.filename}</span>{' '}
                        <span className="diff-stat-add">+{f.additions}</span>{' '}
                        <span className="diff-stat-del">-{f.deletions}</span> ({f.status})
                      </summary>
                      {f.patch ? (
                        <pre className="diff-patch-pre">{f.patch}</pre>
                      ) : (
                        <p className="text-secondary text-sm" style={{ marginTop: 8 }}>Binary or large patch omitted.</p>
                      )}
                    </details>
                  ))}
                </div>
              </div>
            </div>
          )}

          {status === 'success' && summary && (
            <div className="repo-summary">
              {isHistoryMode && (
                <div className="repo-status-card repo-private" style={{ marginBottom: 'var(--space-md)', padding: 'var(--space-md) var(--space-lg)', textAlign: 'left', display: 'flex', flexDirection: 'row', alignItems: 'center', gap: 'var(--space-md)' }}>
                  <div style={{ fontSize: '1.5rem' }}>⏳</div>
                  <div>
                    <h3 style={{ margin: 0, fontSize: '1rem', color: 'var(--text-primary)' }}>Viewing Offline History Entry</h3>
                    <p style={{ margin: 0, fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
                      Interactive source code viewer, code graph, and chat are inactive. Click <strong>Run Live Analysis</strong> to activate.
                    </p>
                  </div>
                </div>
              )}

              <div className="repo-summary-header">
                <div>
                  {(summary.owner || summary.repo) && (
                    <div className="repo-title-badge">
                      <IconGitBranch />
                      <span>
                        {summary.owner}/{summary.repo}
                        {summary.branch ? ` · ${summary.branch}` : ''}
                      </span>
                    </div>
                  )}
                  <h1>Repository Summary</h1>
                  <p className="repo-summary-meta">
                    {summary.files_analyzed} files analyzed
                  </p>
                </div>
                <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 'var(--space-sm)' }}>
                  {(branches.length > 0 || branchesLoading) && (
                    <div className="branch-select-wrap" title="Switch branch to re-analyze">
                      <IconGitBranch />
                      <select
                        className="branch-select"
                        value={selectedBranch || summary.branch || ''}
                        disabled={branchesLoading}
                        aria-label="Switch repository branch"
                        onChange={(e) => {
                          const nextBranch = e.target.value;
                          if (!nextBranch) return;
                          setSelectedBranch(nextBranch);
                          const targetUrl =
                            summary.repoUrl ||
                            repoUrl ||
                            `https://github.com/${summary.owner}/${summary.repo}`;
                          setRepoUrl(targetUrl);
                          handleAnalyze(targetUrl, nextBranch);
                        }}
                      >
                        {branchesLoading ? (
                          <option value="">Loading branches...</option>
                        ) : (
                          branches.map((b) => (
                            <option key={b} value={b}>
                              {b}
                            </option>
                          ))
                        )}
                      </select>
                    </div>
                  )}
                  <div className="export-btn-group" title="Export analysis report">
                    <button type="button" className="export-btn-item" onClick={() => exportAsMarkdown(summary)}>
                      MD
                    </button>
                    <button type="button" className="export-btn-item" onClick={() => exportAsJson(summary)}>
                      JSON
                    </button>
                    <button type="button" className="export-btn-item" onClick={() => exportAsPdf(summary)}>
                      PDF
                    </button>
                  </div>
                  {isHistoryMode && (
                    <button
                      className="btn btn-primary"
                      onClick={() => handleAnalyze(summary.repoUrl, selectedBranch)}
                      id="run-live-analysis-btn"
                    >
                      Run Live Analysis
                    </button>
                  )}
                  <button
                    className="btn btn-secondary btn-new-analysis"
                    onClick={handleNewAnalysis}
                  >
                    Analyze Another
                  </button>
                </div>
              </div>

              {(() => {
                const securityCount = summary.security
                  ? (summary.security.secrets_found?.length || 0) +
                    (summary.security.dependency_vulnerabilities?.length || 0) +
                    (summary.security.python_static_findings?.length || 0) +
                    (summary.security.js_static_findings?.length || 0)
                  : 0;
                const jumpToSection = (id) => {
                  document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                };
                return (
                  <>
                    <div className="summary-stats-grid">
                      <div className="summary-stat-card">
                        <span className="summary-stat-label">Files Analyzed</span>
                        <span className="summary-stat-value">{summary.files_analyzed ?? 0}</span>
                      </div>
                      <div className="summary-stat-card">
                        <span className="summary-stat-label">Tech Stack</span>
                        <span className="summary-stat-value">{summary.tech_stack?.length ?? 0}</span>
                      </div>
                      <div className="summary-stat-card">
                        <span className="summary-stat-label">Key Files</span>
                        <span className="summary-stat-value">{summary.key_files?.length ?? 0}</span>
                      </div>
                      <div className="summary-stat-card">
                        <span className="summary-stat-label">Security Alerts</span>
                        <span className={`summary-stat-value ${securityCount > 0 ? 'warn' : 'ok'}`}>
                          {securityCount}
                        </span>
                      </div>
                    </div>

                    <div className="summary-jump-bar">
                      {summary.job_id && (
                        <button type="button" className="summary-jump-pill" onClick={() => jumpToSection('sec-graph')}>
                          Code Graph
                        </button>
                      )}
                      {summary.job_id && (
                        <button type="button" className="summary-jump-pill" onClick={() => jumpToSection('sec-chat')}>
                          AI Chat
                        </button>
                      )}
                      <button type="button" className="summary-jump-pill" onClick={() => jumpToSection('sec-overview')}>
                        Overview
                      </button>
                      {summary.key_files?.length > 0 && (
                        <button type="button" className="summary-jump-pill" onClick={() => jumpToSection('sec-key-files')}>
                          Key Files
                        </button>
                      )}
                      {summary.security && (
                        <button type="button" className="summary-jump-pill" onClick={() => jumpToSection('sec-security')}>
                          Security
                        </button>
                      )}
                      {!isHistoryMode && (
                        <button type="button" className="summary-jump-pill" onClick={() => jumpToSection('sec-directory')}>
                          Directory
                        </button>
                      )}
                    </div>
                  </>
                );
              })()}

              {summary.job_id && (
                <div id="sec-graph" className="summary-section">
                  <h2><IconGitBranch /> Code Graph</h2>
                  <GraphExplorer
                    jobId={summary.job_id}
                    owner={summary.owner}
                    repo={summary.repo}
                    branch={summary.branch}
                  />
                </div>
              )}

              {status === 'success' && summary.job_id && (
                <div id="sec-chat" className="summary-section">
                  <h2><IconSparkles /> Ask About This Repo</h2>
                  <ChatPanel
                    jobId={summary.job_id}
                    repoContext={isHistoryMode ? summary : null}
                    onSelectSource={handleSelectFileByPath}
                  />
                </div>
              )}

              <div id="sec-overview" className="summary-section">
                <h2><IconLayers /> Overview</h2>
                <div className="overview-subsection">
                  <h3 className="overview-subheading">Motive</h3>
                  <p className="summary-text">{summary.motive}</p>
                </div>
                <div className="overview-subsection">
                  <h3 className="overview-subheading">Code Understanding</h3>
                  <p className="summary-text">{summary.narrative}</p>
                </div>
              </div>

              {summary.architecture && (
                <div className="summary-section">
                  <h2><IconCode /> Architecture</h2>
                  <p className="summary-text">{summary.architecture}</p>
                </div>
              )}

              {summary.tech_stack?.length > 0 && (
                <div className="summary-section">
                  <h2><IconSparkles /> Tech Stack</h2>
                  <div className="tech-stack-tags">
                    {summary.tech_stack.map((tech, i) => (
                      <span key={i} className="tech-tag">{tech}</span>
                    ))}
                  </div>
                </div>
              )}

              {summary.key_files?.length > 0 && (
                <div id="sec-key-files" className="summary-section">
                  <h2><IconFolder /> Key Files</h2>
                  <div className="key-files-list">
                    {summary.key_files.map((file, i) => (
                      <div
                        key={i}
                        className="key-file-item clickable-file-card"
                        onClick={() => handleSelectFileByPath(file.path)}
                      >
                        <code className="key-file-path">📄 {file.path}</code>
                        <p className="key-file-desc">{file.description}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {summary.entry_points?.length > 0 && (
                <div className="summary-section">
                  <h2><IconDoor /> Entry Points</h2>
                  <ul className="entry-points-list">
                    {summary.entry_points.map((ep, i) => (
                      <li key={i}>
                        <code
                          className="clickable-code-tag"
                          onClick={() => handleSelectFileByPath(ep)}
                        >
                          ⚡ {ep}
                        </code>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {summary.notable_patterns?.length > 0 && (
                <div className="summary-section">
                  <h2><IconSparkles /> Notable Patterns</h2>
                  <ul className="patterns-list">
                    {summary.notable_patterns.map((p, i) => (
                      <li key={i}>{p}</li>
                    ))}
                  </ul>
                </div>
              )}
              {summary.security && (
                <div id="sec-security" className="summary-section">
                  <h2><IconLock /> Security & Dependencies</h2>
                  <p className="summary-text security-summary-line">
                    {summary.security.secrets_found.length} potential secret{summary.security.secrets_found.length === 1 ? '' : 's'} found,{' '}
                    {summary.security.dependency_vulnerabilities.length} dependenc{summary.security.dependency_vulnerabilities.length === 1 ? 'y' : 'ies'} with known vulnerabilities,{' '}
                    {summary.security.python_static_findings.length + summary.security.js_static_findings.length} static finding{(summary.security.python_static_findings.length + summary.security.js_static_findings.length) === 1 ? '' : 's'}.
                  </p>

                  {summary.security.secrets_found.length > 0 && (
                    <details className="security-detail-group">
                      <summary>Potential secrets ({summary.security.secrets_found.length})</summary>
                      <div className="key-files-list">
                        {summary.security.secrets_found.map((finding, i) => (
                          <div key={i} className="key-file-item severity-high">
                            <code className="key-file-path">🔴 {finding.path}:{finding.line}</code>
                            <p className="key-file-desc">
                              {finding.kind} — <span className="font-mono">{finding.matched_snippet_redacted}</span>
                            </p>
                          </div>
                        ))}
                      </div>
                    </details>
                  )}

                  {summary.security.dependency_vulnerabilities.length > 0 && (
                    <details className="security-detail-group">
                      <summary>Dependency vulnerabilities ({summary.security.dependency_vulnerabilities.length})</summary>
                      <div className="key-files-list">
                        {summary.security.dependency_vulnerabilities.map((dep, i) => (
                          <div key={i} className="key-file-item severity-high">
                            <code className="key-file-path">🔴 {dep.package}@{dep.version} ({dep.ecosystem})</code>
                            <ul className="patterns-list">
                              {dep.vulnerabilities.map((v, j) => (
                                <li key={j}>{v.id}{v.summary ? ` — ${v.summary}` : ''}</li>
                              ))}
                            </ul>
                          </div>
                        ))}
                      </div>
                    </details>
                  )}

                  {summary.security.python_static_findings.length > 0 && (
                    <details className="security-detail-group">
                      <summary>Python static findings — Bandit ({summary.security.python_static_findings.length})</summary>
                      <div className="key-files-list">
                        {summary.security.python_static_findings.map((finding, i) => (
                          <div
                            key={i}
                            className={`key-file-item clickable-file-card severity-${finding.severity || 'low'}`}
                            onClick={() => finding.path && handleSelectFileByPath(finding.path)}
                          >
                            <code className="key-file-path">
                              {finding.severity === 'high' ? '🔴' : finding.severity === 'medium' ? '🟠' : '🟡'}{' '}
                              {finding.path}:{finding.line}
                            </code>
                            <p className="key-file-desc">{finding.issue}</p>
                          </div>
                        ))}
                      </div>
                    </details>
                  )}

                  {summary.security.js_static_findings.length > 0 && (
                    <details className="security-detail-group">
                      <summary>JS static findings ({summary.security.js_static_findings.length})</summary>
                      <div className="key-files-list">
                        {summary.security.js_static_findings.map((finding, i) => (
                          <div
                            key={i}
                            className="key-file-item clickable-file-card severity-medium"
                            onClick={() => handleSelectFileByPath(finding.path)}
                          >
                            <code className="key-file-path">🟠 {finding.path}:{finding.line}</code>
                            <p className="key-file-desc">{finding.kind} — <span className="font-mono">{finding.snippet}</span></p>
                          </div>
                        ))}
                      </div>
                      <p className="issues-disclaimer">{summary.security.js_static_findings_disclaimer}</p>
                    </details>
                  )}
                </div>
              )}

              {summary.potential_issues?.length > 0 && (
                <div className="summary-section">
                  <h2><IconAlert /> Potential Issues</h2>

                  <div className="key-files-list">
                    {summary.potential_issues.map((item, i) => (
                      <div
                        key={i}
                        className={`key-file-item clickable-file-card severity-${item.severity || "low"}`}
                        onClick={() => item.path && handleSelectFileByPath(item.path)}
                      >
                        <code className="key-file-path">
                          {item.severity === "high"
                            ? "🔴"
                            : item.severity === "medium"
                              ? "🟠"
                              : "🟡"}{" "}
                          {item.path}
                        </code>

                        <p className="key-file-desc">
                          {item.issue}
                        </p>
                      </div>
                    ))}
                  </div>

                  <p className="issues-disclaimer">
                    AI-flagged from a code read, not a full static analysis — treat these as
                    pointers to investigate, not guaranteed bugs.
                  </p>
                </div>
              )}

              {!isHistoryMode && (
                <div id="sec-directory" className="summary-section">
                  <h2><IconTree /> Interactive Repository Directory</h2>
                  <FileExplorer
                    fileTree={summary.file_tree}
                    allFiles={summary.all_files}
                    owner={summary.owner}
                    repo={summary.repo}
                    onSelectFile={(node) => setSelectedFile(node)}
                    selectedFile={selectedFile}
                  />
                </div>
              )}

            </div>
          )}

          {selectedFile && (
            <CodeViewerModal
              file={selectedFile}
              owner={summary?.owner}
              repo={summary?.repo}
              onClose={() => setSelectedFile(null)}
            />
          )}

          {showConnectModal && (
            <ConnectGithubModal
              onClose={() => setShowConnectModal(false)}
              onSuccess={handleConnectGithubSuccess}
            />
          )}
        </div>
      </div>
    </div>
    </>
  );
}
