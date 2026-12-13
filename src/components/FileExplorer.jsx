import { useState, useMemo } from 'react';

/**
 * Get file icon based on extension/filename
 */
function getFileIcon(filename) {
  const name = filename.toLowerCase();
  if (name.endsWith('.js') || name.endsWith('.jsx')) return '⚡';
  if (name.endsWith('.ts') || name.endsWith('.tsx')) return '🟦';
  if (name.endsWith('.py')) return '🐍';
  if (name.endsWith('.html')) return '🌐';
  if (name.endsWith('.css') || name.endsWith('.scss')) return '🎨';
  if (name.endsWith('.json')) return '📋';
  if (name.endsWith('.md')) return '📝';
  if (name.endsWith('.py') || name.endsWith('.go') || name.endsWith('.rs')) return '⚙️';
  if (name === 'dockerfile') return '🐳';
  return '📄';
}

function formatBytes(bytes) {
  if (bytes < 1024) return bytes + ' B';
  const kb = (bytes / 1024).toFixed(1);
  return kb + ' KB';
}

/**
 * Recursive File/Folder Tree Node Component
 */
function TreeNode({ node, depth = 0, onSelectFile, searchTerm, selectedFilePath }) {
  const [isOpen, setIsOpen] = useState(depth < 2); // Auto-expand top 2 levels

  if (node.type === 'folder') {
    const hasChildren = node.children && node.children.length > 0;
    
    // Filter matching if search term active
    if (searchTerm) {
      const matchInSelf = node.name.toLowerCase().includes(searchTerm.toLowerCase());
      const hasMatchingChild = node.children.some(c => 
        c.type === 'file' ? c.path.toLowerCase().includes(searchTerm.toLowerCase()) : true
      );
      if (!matchInSelf && !hasMatchingChild) return null;
    }

    return (
      <div className="tree-folder-node">
        <div 
          className="tree-node-row tree-folder-row"
          style={{ paddingLeft: `${depth * 16 + 12}px` }}
          onClick={() => setIsOpen(!isOpen)}
        >
          <span className={`tree-arrow ${isOpen ? 'open' : ''}`}>▶</span>
          <span className="tree-icon">{isOpen ? '📂' : '📁'}</span>
          <span className="tree-node-name font-mono">{node.name}</span>
          <span className="tree-badge">{node.children ? node.children.length : 0} items</span>
        </div>

        {isOpen && hasChildren && (
          <div className="tree-folder-children">
            {node.children.map((child, idx) => (
              <TreeNode 
                key={idx}
                node={child}
                depth={depth + 1}
                onSelectFile={onSelectFile}
                searchTerm={searchTerm}
                selectedFilePath={selectedFilePath}
              />
            ))}
          </div>
        )}
      </div>
    );
  }

  // File Node
  if (searchTerm && !node.path.toLowerCase().includes(searchTerm.toLowerCase())) {
    return null;
  }

  const isSelected = selectedFilePath === node.path;

  return (
    <div 
      className={`tree-node-row tree-file-row ${isSelected ? 'selected' : ''}`}
      style={{ paddingLeft: `${depth * 16 + 28}px` }}
      onClick={() => onSelectFile(node)}
    >
      <span className="tree-icon">{getFileIcon(node.name)}</span>
      <span className="tree-node-name font-mono">{node.name}</span>
      <span className="tree-file-size">{formatBytes(node.size || 0)}</span>
    </div>
  );
}

export default function FileExplorer({ fileTree, allFiles, owner, repo, onSelectFile, selectedFile }) {
  const [searchTerm, setSearchTerm] = useState('');

  const totalFiles = useMemo(() => {
    return allFiles ? allFiles.length : 0;
  }, [allFiles]);

  return (
    <div className="file-explorer-container">
      <div className="file-explorer-header">
        <div className="file-explorer-title">
          <h3>📂 Repository Files ({totalFiles})</h3>
          <p className="text-secondary text-sm">Click any file to view its source code</p>
        </div>

        <div className="file-search-wrapper">
          <input 
            type="text" 
            className="file-search-input"
            placeholder="🔍 Search files..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
          {searchTerm && (
            <button className="search-clear-btn" onClick={() => setSearchTerm('')}>✕</button>
          )}
        </div>
      </div>

      <div className="file-tree-view">
        {fileTree && fileTree.length > 0 ? (
          fileTree.map((node, idx) => (
            <TreeNode 
              key={idx}
              node={node}
              depth={0}
              onSelectFile={onSelectFile}
              searchTerm={searchTerm}
              selectedFilePath={selectedFile?.path}
            />
          ))
        ) : (
          <div className="empty-tree">No files found.</div>
        )}
      </div>
    </div>
  );
}
