import { auth } from '../firebase/config';

const API_BASE = (import.meta.env.VITE_API_URL || '/api').trim().replace(/\/+$/, '');

/**
 * Get the current Firebase user's ID token for backend authentication.
 */
async function getAuthHeaders() {
  const user = auth.currentUser;
  if (!user) {
    throw new Error('Not authenticated');
  }
  const token = await user.getIdToken();
  return {
    'Content-Type': 'application/json',
    'Authorization': `Bearer ${token}`,
  };
}

/**
 * Check if the current user has connected their GitHub account for repo access.
 * @returns {{ connected: boolean, github_username: string }}
 */
export async function checkGithubStatus() {
  const headers = await getAuthHeaders();
  const resp = await fetch(`${API_BASE}/auth/github/status`, { headers });
  if (!resp.ok) throw new Error('Failed to check GitHub status');
  return resp.json();
}

/**
 * Start the GitHub OAuth connection flow in a popup window.
 * Returns a Promise that resolves when the popup completes the OAuth flow.
 */
export function connectGithub() {
  // Open popup synchronously to prevent browser popup blockers
  const width = 600;
  const height = 700;
  const left = window.screenX + (window.outerWidth - width) / 2;
  const top = window.screenY + (window.outerHeight - height) / 2;

  const popup = window.open(
    'about:blank',
    'github-connect',
    `width=${width},height=${height},left=${left},top=${top},toolbar=no,menubar=no`
  );

  if (!popup) {
    return Promise.reject(new Error('Popup blocked. Please allow popups for this site.'));
  }

  // Write a simple loading message style inside the blank popup
  try {
    popup.document.write(`
      <html>
        <head>
          <title>Connecting to GitHub...</title>
          <style>
            body {
              font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
              display: flex;
              flex-direction: column;
              align-items: center;
              justify-content: center;
              height: 100vh;
              background-color: #0a0e17;
              color: #f0f2f5;
              margin: 0;
            }
            .spinner {
              border: 3px solid rgba(240, 242, 245, 0.1);
              width: 32px;
              height: 32px;
              border-radius: 50%;
              border-left-color: #58a6ff;
              animation: spin 1s linear infinite;
              margin-bottom: 16px;
            }
            @keyframes spin {
              0% { transform: rotate(0deg); }
              100% { transform: rotate(360deg); }
            }
          </style>
        </head>
        <body>
          <div class="spinner"></div>
          <div>Connecting to GitHub, please wait...</div>
        </body>
      </html>
    `);
  } catch (e) {
    // Ignore cross-origin or document writing failures if any
  }

  return new Promise((resolve, reject) => {
    (async () => {
      try {
        const headers = await getAuthHeaders();

        // Get the GitHub OAuth redirect URL from the backend
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 25000);
        let resp;
        try {
          resp = await fetch(`${API_BASE}/auth/github/connect`, {
            headers,
            signal: controller.signal,
          });
        } finally {
          clearTimeout(timeoutId);
        }

        if (!resp.ok) {
          popup.close();
          const errData = await resp.json().catch(() => ({ detail: 'Failed to start GitHub connection' }));
          throw new Error(errData.detail || 'Failed to start GitHub connection');
        }
        const { redirect_url } = await resp.json();
        if (!redirect_url) {
          popup.close();
          throw new Error('Backend did not return a GitHub OAuth URL.');
        }

        // Update popup location to redirect to GitHub
        popup.location.replace(redirect_url);

        // Listen for the postMessage from the callback page
        function handleMessage(event) {
          if (event.data?.type === 'GITHUB_CONNECTED') {
            window.removeEventListener('message', handleMessage);
            clearInterval(pollTimer);
            resolve();
            return;
          }
          if (event.data?.type === 'GITHUB_CONNECT_FAILED') {
            window.removeEventListener('message', handleMessage);
            clearInterval(pollTimer);
            popup.close();
            reject(new Error('GitHub authorization was cancelled or failed.'));
          }
        }
        window.addEventListener('message', handleMessage);

        // Also poll in case postMessage fails (e.g. cross-origin issues)
        const pollTimer = setInterval(() => {
          if (popup.closed) {
            clearInterval(pollTimer);
            window.removeEventListener('message', handleMessage);
            // Give a short delay then resolve — the popup may have already sent the message
            setTimeout(() => resolve(), 500);
          }
        }, 500);

      } catch (err) {
        popup.close();
        reject(err);
      }
    })();
  });
}

/**
 * Submit a repository URL for summarization.
 * @param {string} repoUrl - GitHub repository URL
 * @returns {Promise<object>} Summary result or error object
 */
/**
 * Kick off repo analysis and poll until it completes.
 *
 * The backend now runs the clone+parse+LLM work as a background job
 * instead of blocking the request — POST /summarize returns a job_id
 * immediately, and we poll GET /summarize/{job_id} until status is
 * 'done' or 'error'. onProgress (optional) is called with the raw
 * status string on each poll, useful for updating a loading message.
 */
export async function getRepoBranches(repoUrl) {
  const headers = await getAuthHeaders();
  const resp = await fetch(
    `${API_BASE}/branches?repo_url=${encodeURIComponent(repoUrl)}`,
    { headers }
  );
  if (!resp.ok) {
    return { default_branch: null, branches: [] };
  }
  return resp.json();
}

export async function summarizeRepo(repoUrl, onProgress, branch = null) {
  const headers = await getAuthHeaders();
  const payload = branch ? { repo_url: repoUrl, branch } : { repo_url: repoUrl };
  const resp = await fetch(`${API_BASE}/summarize`, {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
  });

  if (!resp.ok) {
    const error = await resp.json().catch(() => ({ detail: 'Request failed' }));
    throw new Error(error.detail || 'Failed to summarize repository');
  }

  const data = await resp.json();

  // private_repo / token_error / forbidden come back as an immediate
  // error object with no job_id — pass those straight through.
  if (data.error) {
    return data;
  }

  const jobId = data.job_id;
  const pollHeaders = await getAuthHeaders();

  while (true) {
    await new Promise((r) => setTimeout(r, 1500));

    const pollResp = await fetch(`${API_BASE}/summarize/${jobId}`, { headers: pollHeaders });
    if (!pollResp.ok) {
      throw new Error('Lost track of the analysis job. Please try again.');
    }
    const job = await pollResp.json();

    if (onProgress) onProgress(job.status);

    if (job.status === 'done') {
      // job_id isn't part of the result dict itself — attach it so callers
      // (Dashboard -> GraphExplorer) can fetch /graph/{job_id} without the
      // backend needing to duplicate it inside every summary response.
      return { ...job.result, job_id: jobId };
    }
    if (job.status === 'error') {
      throw new Error(job.error || 'Repository analysis failed');
    }
    // 'pending' or 'running' — keep polling
  }
}

/**
 * Fetch the full node-link graph for a completed summarize job.
 * @param {string} jobId
 * @returns {Promise<{nodes: object[], edges: object[]}>}
 */
export async function getGraph(jobId) {
  const headers = await getAuthHeaders();
  const resp = await fetch(`${API_BASE}/graph/${jobId}`, { headers });
  if (!resp.ok) {
    const error = await resp.json().catch(() => ({ detail: 'Failed to load graph' }));
    throw new Error(error.detail || 'Failed to load graph');
  }
  return resp.json();
}

/**
 * Fetch a single node's attrs, evidence sentences, and direct connections.
 * @param {string} jobId
 * @param {string} path - node id (file path) to look up
 */
export async function getGraphNode(jobId, path) {
  const headers = await getAuthHeaders();
  const resp = await fetch(`${API_BASE}/graph/${jobId}/node?path=${encodeURIComponent(path)}`, { headers });
  if (!resp.ok) {
    const error = await resp.json().catch(() => ({ detail: 'Failed to load node detail' }));
    throw new Error(error.detail || 'Failed to load node detail');
  }
  return resp.json();
}

/**
 * Fetch the aggregated cluster view for one folder level — child folders
 * collapsed into a single node each, files at this level left individual.
 * Never fetches the whole graph; each drill-down is its own small call.
 * @param {string} jobId
 * @param {string} path - folder being drilled into; '' for root level
 */
export async function getGraphCluster(jobId, path = '') {
  const headers = await getAuthHeaders();
  const resp = await fetch(`${API_BASE}/graph/${jobId}/cluster?path=${encodeURIComponent(path)}`, { headers });
  if (!resp.ok) {
    const error = await resp.json().catch(() => ({ detail: 'Failed to load cluster view' }));
    throw new Error(error.detail || 'Failed to load cluster view');
  }
  return resp.json();
}

/**
 * Fetch a file's raw source content for the code viewer modal.
 * @param {string} jobId
 * @param {string} path
 */
export async function getGraphFile(jobId, path, repo = null, branch = null) {
  const headers = await getAuthHeaders();
  const params = new URLSearchParams({ path });
  if (repo) params.set('repo', repo);
  if (branch) params.set('branch', branch);
  const resp = await fetch(`${API_BASE}/graph/${jobId}/file?${params.toString()}`, { headers });
  if (!resp.ok) {
    const error = await resp.json().catch(() => ({ detail: 'Failed to load file content' }));
    throw new Error(error.detail || 'Failed to load file content');
  }
  return resp.json();
}

/**
 * Ask a question about a completed analysis job (hybrid RAG chat).
 * @param {string} jobId
 * @param {string} question
 * @returns {Promise<{answer: string, sources: {path: string, chunk_type: string}[]}>}
 */
export async function sendChatMessage(jobId, question, repoContext = null) {
  const headers = await getAuthHeaders();
  const payload = repoContext ? { question, repo_context: repoContext } : { question };
  const resp = await fetch(`${API_BASE}/chat/${jobId}`, {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
  });
  if (!resp.ok) {
    const error = await resp.json().catch(() => ({ detail: 'Failed to get a chat response' }));
    throw new Error(error.detail || 'Failed to get a chat response');
  }
  return resp.json();
}

export async function analyzeDiff(url) {
  const headers = await getAuthHeaders();
  const resp = await fetch(`${API_BASE}/analyze-diff`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ url }),
  });
  if (!resp.ok) {
    const error = await resp.json().catch(() => ({ detail: 'Failed to analyze diff' }));
    throw new Error(error.detail || 'Failed to analyze diff');
  }
  return resp.json();
}

/**
 * Disconnect the GitHub account.
 */
export async function disconnectGithub() {
  const headers = await getAuthHeaders();
  const resp = await fetch(`${API_BASE}/auth/github/disconnect`, {
    method: 'POST',
    headers,
  });
  if (!resp.ok) throw new Error('Failed to disconnect GitHub');
  return resp.json();
}

/**
 * Save a GitHub Personal Access Token (PAT).
 */
export async function saveGithubPat(token) {
  const headers = await getAuthHeaders();
  const resp = await fetch(`${API_BASE}/auth/github/save_pat`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ token }),
  });
  if (!resp.ok) {
    const errData = await resp.json().catch(() => ({ detail: 'Failed to save token' }));
    throw new Error(errData.detail || 'Failed to save token');
  }
  return resp.json();
}

