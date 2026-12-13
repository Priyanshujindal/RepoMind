function triggerDownload(filename, content, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

function repoSlug(summary) {
  const owner = summary?.owner || 'repo';
  const repo = summary?.repo || 'analysis';
  const branch = summary?.branch ? `-${summary.branch.replace(/[^a-zA-Z0-9_-]/g, '_')}` : '';
  return `${owner}-${repo}${branch}`;
}

export function exportAsJson(summary) {
  const slug = repoSlug(summary);
  triggerDownload(`${slug}-report.json`, JSON.stringify(summary, null, 2), 'application/json');
}

export function buildMarkdownReport(summary) {
  const title = summary?.owner && summary?.repo ? `${summary.owner}/${summary.repo}` : 'Repository';
  const lines = [
    `# RepoMind Analysis: ${title}`,
    '',
    `- **Files Analyzed:** ${summary?.files_analyzed ?? 0}`,
    summary?.branch ? `- **Branch:** \`${summary.branch}\`` : null,
    summary?.tech_stack?.length ? `- **Tech Stack:** ${summary.tech_stack.join(', ')}` : null,
    '',
    '## Overview',
    '',
    '### Motive',
    summary?.motive || 'N/A',
    '',
    '### Code Understanding',
    summary?.narrative || 'N/A',
    '',
  ].filter((l) => l !== null);

  if (summary?.architecture) {
    lines.push('## Architecture', '', summary.architecture, '');
  }

  if (summary?.key_files?.length) {
    lines.push('## Key Files', '');
    summary.key_files.forEach((f) => {
      lines.push(`- \`${f.path}\` — ${f.description}`);
    });
    lines.push('');
  }

  if (summary?.entry_points?.length) {
    lines.push('## Entry Points', '');
    summary.entry_points.forEach((ep) => lines.push(`- \`${ep}\``));
    lines.push('');
  }

  if (summary?.notable_patterns?.length) {
    lines.push('## Notable Patterns', '');
    summary.notable_patterns.forEach((p) => lines.push(`- ${p}`));
    lines.push('');
  }

  if (summary?.security) {
    const sec = summary.security;
    const secrets = sec.secrets_found || [];
    const deps = sec.dependency_vulnerabilities || [];
    const py = sec.python_static_findings || [];
    const js = sec.js_static_findings || [];

    lines.push(
      '## Security & Dependencies',
      '',
      `- **Potential Secrets:** ${secrets.length}`,
      `- **Dependency Vulnerabilities:** ${deps.length}`,
      `- **Static Findings:** ${py.length + js.length}`,
      ''
    );

    secrets.forEach((s) => lines.push(`- [Secret] \`${s.path}:${s.line}\` (${s.kind})`));
    deps.forEach((d) =>
      lines.push(
        `- [Dependency] \`${d.package}@${d.version}\` (${d.ecosystem}): ${(d.vulnerabilities || []).map((v) => v.id).join(', ')}`
      )
    );
    py.forEach((f) => lines.push(`- [Bandit ${f.severity}] \`${f.path}:${f.line}\` — ${f.issue}`));
    js.forEach((f) => lines.push(`- [JS Static] \`${f.path}:${f.line}\` (${f.kind})`));
    lines.push('');
  }

  if (summary?.potential_issues?.length) {
    lines.push('## Potential Issues', '');
    summary.potential_issues.forEach((item) => {
      lines.push(`- **[${item.severity || 'low'}]** \`${item.path}\` — ${item.issue}`);
    });
    lines.push('');
  }

  return lines.join('\n');
}

export function exportAsMarkdown(summary) {
  const slug = repoSlug(summary);
  triggerDownload(`${slug}-report.md`, buildMarkdownReport(summary), 'text/markdown;charset=utf-8');
}

function escapeHtml(str) {
  return String(str || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

export function exportAsPdf(summary) {
  const title = summary?.owner && summary?.repo ? `${summary.owner}/${summary.repo}` : 'Repository';
  const sec = summary?.security || {};
  const secTotal =
    (sec.secrets_found?.length || 0) +
    (sec.dependency_vulnerabilities?.length || 0) +
    (sec.python_static_findings?.length || 0) +
    (sec.js_static_findings?.length || 0);

  const win = window.open('', '_blank', 'width=900,height=700');
  if (!win) return;

  win.document.write(`<!DOCTYPE html>
<html>
<head>
  <title>RepoMind Report — ${escapeHtml(title)}</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #0f172a; margin: 36px; line-height: 1.55; }
    h1 { font-size: 22px; margin: 0 0 6px; }
    h2 { font-size: 16px; margin: 22px 0 8px; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; }
    h3 { font-size: 13px; margin: 12px 0 4px; color: #475569; text-transform: uppercase; letter-spacing: 0.04em; }
    .meta { color: #475569; font-size: 13px; margin-bottom: 16px; }
    .tag { display: inline-block; background: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 999px; padding: 2px 9px; font-size: 12px; margin: 2px 4px 2px 0; }
    code { background: #f1f5f9; padding: 1px 5px; border-radius: 4px; font-size: 12px; }
    ul { padding-left: 18px; }
    li { margin-bottom: 4px; font-size: 13px; }
    p { font-size: 13.5px; margin: 4px 0 10px; }
  </style>
</head>
<body>
  <h1>RepoMind Analysis: ${escapeHtml(title)}</h1>
  <div class="meta">
    Files Analyzed: <strong>${summary?.files_analyzed ?? 0}</strong>
    ${summary?.branch ? ` &middot; Branch: <code>${escapeHtml(summary.branch)}</code>` : ''}
    &middot; Security Alerts: <strong>${secTotal}</strong>
  </div>
  ${summary?.tech_stack?.length ? `<div>${summary.tech_stack.map((t) => `<span class="tag">${escapeHtml(t)}</span>`).join('')}</div>` : ''}
  <h2>Overview</h2>
  <h3>Motive</h3>
  <p>${escapeHtml(summary?.motive || 'N/A')}</p>
  <h3>Code Understanding</h3>
  <p>${escapeHtml(summary?.narrative || 'N/A')}</p>
  ${summary?.architecture ? `<h2>Architecture</h2><p>${escapeHtml(summary.architecture)}</p>` : ''}
  ${summary?.key_files?.length ? `<h2>Key Files</h2><ul>${summary.key_files.map((f) => `<li><code>${escapeHtml(f.path)}</code> — ${escapeHtml(f.description)}</li>`).join('')}</ul>` : ''}
  ${summary?.entry_points?.length ? `<h2>Entry Points</h2><ul>${summary.entry_points.map((ep) => `<li><code>${escapeHtml(ep)}</code></li>`).join('')}</ul>` : ''}
  ${summary?.potential_issues?.length ? `<h2>Potential Issues</h2><ul>${summary.potential_issues.map((i) => `<li><strong>[${escapeHtml(i.severity || 'low')}]</strong> <code>${escapeHtml(i.path)}</code> — ${escapeHtml(i.issue)}</li>`).join('')}</ul>` : ''}
</body>
</html>`);
  win.document.close();
  win.focus();
  setTimeout(() => win.print(), 250);
}
