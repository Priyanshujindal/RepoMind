import { useState, useMemo, useEffect } from 'react';
import { IconFolder, IconSearch, IconClose } from './Icons';

function getFileBadge(filename) {
  const lower = filename.toLowerCase();
  if (lower.endsWith('.jsx')) return { label: 'JSX', cls: 'ext-js' };
  if (lower.endsWith('.js') || lower.endsWith('.mjs')) return { label: 'JS', cls: 'ext-js' };
  if (lower.endsWith('.tsx')) return { label: 'TSX', cls: 'ext-ts' };
  if (lower.endsWith('.ts')) return { label: 'TS', cls: 'ext-ts' };
  if (lower.endsWith('.py')) return { label: 'PY', cls: 'ext-py' };
  if (lower.endsWith('.html')) return { label: 'HTML', cls: 'ext-web' };
  if (lower.endsWith('.css') || lower.endsWith('.scss')) return { label: 'CSS', cls: 'ext-web' };
  if (lower.endsWith('.json')) return { label: 'JSON', cls: 'ext-cfg' };
  if (lower.endsWith('.yml') || lower.endsWith('.yaml')) return { label: 'YML', cls: 'ext-cfg' };
  if (lower.endsWith('.md')) return { label: 'MD', cls: '' };
  if (lower === 'dockerfile') return { label: 'DOCK', cls: 'ext-ts' };
  const ext = lower.includes('.') ? lower.split('.').pop().slice(0, 4).toUpperCase() : 'FILE';
  return { label: ext || 'FILE', cls: '' };
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  const kb = (bytes / 1024).toFixed(1);
  return `${kb} KB`;
}

function hasMatchingDescendant(node, query) {
  if (!query) return true;
  const q = query.toLowerCase();
  if (node.type === 'file') {
    return (node.path || node.name).toLowerCase().includes(q);
  }
  if (node.name.toLowerCase().includes(q)) return true;
  return (node.children || []).some((child) => hasMatchingDescendant(child, query));
}

function TreeNode({
  node,
  depth = 0,
  onSelectFile,
  searchTerm,
  selectedFilePath,
  expandSignal,
}) {
  const [isOpen, setIsOpen] = useState(depth < 2);

  useEffect(() => {
    if (expandSignal.mode === 'expand') setIsOpen(true);
    else if (expandSignal.mode === 'collapse') setIsOpen(false);
  }, [expandSignal]);

  if (searchTerm && !hasMatchingDescendant(node, searchTerm)) {
    return null;
  }

  if (node.type === 'folder') {
    const children = node.children || [];
    const hasChildren = children.length > 0;
    const effectiveOpen = searchTerm ? true : isOpen;
    const count = children.length;

    return (
      <div className="tree-folder-node">
        <div
          className="tree-node-row tree-folder-row"
          style={{ paddingLeft: `${depth * 18 + 14}px` }}
          onClick={() => setIsOpen((prev) => !prev)}
        >
          <span className={`tree-arrow ${effectiveOpen ? 'open' : ''}`}>
            <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <polyline points="9 18 15 12 9 6" />
            </svg>
          </span>
          <IconFolder className="tree-folder-svg" />
          <span className="tree-node-name font-mono">{node.name}</span>
          <span className="tree-badge">
            {count} {count === 1 ? 'item' : 'items'}
          </span>
        </div>

        {effectiveOpen && hasChildren && (
          <div className="tree-folder-children">
            {children.map((child, idx) => (
              <TreeNode
                key={child.path || `${child.name}-${idx}`}
                node={child}
                depth={depth + 1}
                onSelectFile={onSelectFile}
                searchTerm={searchTerm}
                selectedFilePath={selectedFilePath}
                expandSignal={expandSignal}
              />
            ))}
          </div>
        )}
      </div>
    );
  }

  const isSelected = selectedFilePath === node.path;
  const badge = getFileBadge(node.name);

  return (
    <div
      className={`tree-node-row tree-file-row ${isSelected ? 'selected' : ''}`}
      style={{ paddingLeft: `${depth * 18 + 34}px` }}
      onClick={() => onSelectFile(node)}
      title={node.path}
    >
      <span className={`tree-ext-badge ${badge.cls}`}>{badge.label}</span>
      <span className="tree-node-name font-mono">{node.name}</span>
      <span className="tree-file-size">{formatBytes(node.size || 0)}</span>
    </div>
  );
}

export default function FileExplorer({ fileTree, allFiles, onSelectFile, selectedFile }) {
  const [searchTerm, setSearchTerm] = useState('');
  const [expandSignal, setExpandSignal] = useState({ mode: 'default', tick: 0 });

  const totalFiles = useMemo(() => (allFiles ? allFiles.length : 0), [allFiles]);
  const hasVisibleNodes = useMemo(
    () => (fileTree || []).some((node) => hasMatchingDescendant(node, searchTerm)),
    [fileTree, searchTerm]
  );

  return (
    <div className="file-explorer-container">
      <div className="file-explorer-header">
        <div className="file-explorer-title">
          <h3>Repository Files ({totalFiles})</h3>
          <p className="text-secondary text-sm">Click any file to view its source code</p>
        </div>

        <div className="file-explorer-controls">
          <button
            type="button"
            className="file-tree-action-btn"
            onClick={() => setExpandSignal((s) => ({ mode: 'expand', tick: s.tick + 1 }))}
          >
            Expand all
          </button>
          <button
            type="button"
            className="file-tree-action-btn"
            onClick={() => setExpandSignal((s) => ({ mode: 'collapse', tick: s.tick + 1 }))}
          >
            Collapse all
          </button>

          <div className="file-search-wrapper">
            <IconSearch size={14} className="file-search-icon" />
            <input
              type="text"
              className="file-search-input"
              placeholder="Filter files..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              aria-label="Filter repository files"
            />
            {searchTerm && (
              <button
                type="button"
                className="search-clear-btn"
                onClick={() => setSearchTerm('')}
                aria-label="Clear file filter"
              >
                <IconClose size={13} />
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="file-tree-view">
        {fileTree && fileTree.length > 0 && hasVisibleNodes ? (
          fileTree.map((node, idx) => (
            <TreeNode
              key={node.path || `${node.name}-${idx}`}
              node={node}
              depth={0}
              onSelectFile={onSelectFile}
              searchTerm={searchTerm}
              selectedFilePath={selectedFile?.path}
              expandSignal={expandSignal}
            />
          ))
        ) : (
          <div className="empty-tree">
            {searchTerm ? `No files match "${searchTerm}".` : 'No files found.'}
          </div>
        )}
      </div>
    </div>
  );
}
