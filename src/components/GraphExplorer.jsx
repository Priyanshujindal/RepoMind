import { useState, useMemo, useEffect, useCallback, useRef } from 'react';
import { getGraphCluster, getGraphNode, getGraphFile } from '../services/api';
import CodeViewerModal from './CodeViewerModal';
import { IconGitBranch } from './Icons';

const CANVAS_WIDTH = 720;
const CANVAS_HEIGHT = 420;
const NODE_PADDING = 40;

// Edge-type styling. When an aggregated cluster edge carries more than one
// relation, the dominant one (highest underlying count, tie broken by this
// priority order) decides the colour/marker — API_CALL wins ties because a
// cross-tier frontend→backend link is the most interesting thing to surface.
const EDGE_PRIORITY = ['API_CALL', 'CALLS', 'IMPORTS'];
const EDGE_STYLE = {
  IMPORTS: { className: 'graph-edge-imports', marker: 'arrow-imports', label: 'Imports' },
  CALLS: { className: 'graph-edge-calls', marker: 'arrow-calls', label: 'Calls' },
  API_CALL: { className: 'graph-edge-api', marker: 'arrow-api', label: 'API call' },
};
const DEFAULT_EDGE_STYLE = { className: 'graph-edge-default', marker: 'arrow-default', label: 'Related' };

function edgeRelations(edge) {
  // Cluster edges carry a `relations` map; full-graph edges carry a single
  // `relation` string. Normalize both to a { relation: count } object.
  if (edge.relations && Object.keys(edge.relations).length > 0) return edge.relations;
  if (edge.relation) return { [edge.relation]: edge.count || 1 };
  return {};
}

function primaryRelation(edge) {
  const rels = edgeRelations(edge);
  let best = null;
  let bestCount = -1;
  for (const [rel, count] of Object.entries(rels)) {
    const pri = EDGE_PRIORITY.indexOf(rel);
    const bestPri = best === null ? 99 : EDGE_PRIORITY.indexOf(best);
    if (count > bestCount || (count === bestCount && pri !== -1 && (bestPri === -1 || pri < bestPri))) {
      best = rel;
      bestCount = count;
    }
  }
  return best;
}

function edgeStyleFor(edge) {
  return EDGE_STYLE[primaryRelation(edge)] || DEFAULT_EDGE_STYLE;
}

function relationSummary(edge) {
  const rels = edgeRelations(edge);
  const entries = Object.entries(rels);
  if (entries.length === 0) return 'related';
  return entries
    .sort((a, b) => b[1] - a[1])
    .map(([rel, count]) => `${(EDGE_STYLE[rel] || DEFAULT_EDGE_STYLE).label} ×${count}`)
    .join(', ');
}

/**
 * Minimal Fruchterman-Reingold-style force layout, computed once per cluster
 * view. No d3 dependency — cluster views are always small (a handful of
 * nodes, per build_cluster_view's whole point), so a synchronous layout pass
 * here is cheap regardless of total repo size. Seeded on a circle (not
 * Math.random) so the same input always lays out the same way.
 */
function computeLayout(nodes, edges) {
  const positions = new Map();
  const n = nodes.length;
  if (n === 0) return positions;

  const angleStep = (2 * Math.PI) / n;
  const seedRadius = Math.min(CANVAS_WIDTH, CANVAS_HEIGHT) / 3;
  nodes.forEach((node, i) => {
    positions.set(node.id, {
      x: CANVAS_WIDTH / 2 + Math.cos(i * angleStep) * seedRadius,
      y: CANVAS_HEIGHT / 2 + Math.sin(i * angleStep) * seedRadius,
    });
  });

  if (n === 1) return positions;

  const idToIndex = new Map(nodes.map((node, i) => [node.id, i]));
  const area = CANVAS_WIDTH * CANVAS_HEIGHT;
  const k = Math.sqrt(area / n);
  const iterations = 200;

  for (let iter = 0; iter < iterations; iter++) {
    const disp = nodes.map(() => ({ x: 0, y: 0 }));

    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const a = positions.get(nodes[i].id);
        const b = positions.get(nodes[j].id);
        let dx = a.x - b.x;
        let dy = a.y - b.y;
        const dist = Math.sqrt(dx * dx + dy * dy) || 0.01;
        const force = (k * k) / dist;
        dx = (dx / dist) * force;
        dy = (dy / dist) * force;
        disp[i].x += dx;
        disp[i].y += dy;
        disp[j].x -= dx;
        disp[j].y -= dy;
      }
    }

    for (const edge of edges) {
      const i = idToIndex.get(edge.source);
      const j = idToIndex.get(edge.target);
      if (i == null || j == null || i === j) continue;
      const a = positions.get(nodes[i].id);
      const b = positions.get(nodes[j].id);
      let dx = a.x - b.x;
      let dy = a.y - b.y;
      const dist = Math.sqrt(dx * dx + dy * dy) || 0.01;
      const force = (dist * dist) / k;
      dx = (dx / dist) * force;
      dy = (dy / dist) * force;
      disp[i].x -= dx;
      disp[i].y -= dy;
      disp[j].x += dx;
      disp[j].y += dy;
    }

    const temperature = Math.max(1, 12 * (1 - iter / iterations));
    nodes.forEach((node, i) => {
      const d = disp[i];
      const len = Math.sqrt(d.x * d.x + d.y * d.y) || 0.01;
      const limited = Math.min(len, temperature);
      const pos = positions.get(node.id);
      pos.x = Math.max(NODE_PADDING, Math.min(CANVAS_WIDTH - NODE_PADDING, pos.x + (d.x / len) * limited));
      pos.y = Math.max(NODE_PADDING, Math.min(CANVAS_HEIGHT - NODE_PADDING, pos.y + (d.y / len) * limited));
    });
  }

  enforceMinSpacing(nodes, positions);

  return positions;
}

const _clampX = (v) => Math.max(NODE_PADDING, Math.min(CANVAS_WIDTH - NODE_PADDING, v));
const _clampY = (v) => Math.max(NODE_PADDING, Math.min(CANVAS_HEIGHT - NODE_PADDING, v));

// Axis-aligned keep-out box for a node: its circle plus the label drawn
// below it. Labels are far wider than tall (monospace, ~6.6px/char at 11px),
// so a box model separates far better than one isotropic radius could — that
// mismatch is what let labels overlap horizontally at dense levels.
function _nodeBox(node, pos, clusterSize) {
  const r = nodeRadius(node);
  const halfW = Math.max(r, (nodeLabel(node, clusterSize).length * 6.6 + 6) / 2);
  return {
    left: pos.x - halfW,
    right: pos.x + halfW,
    top: pos.y - r,
    bottom: pos.y + r + 18, // label baseline sits at r+15; +3 for the descender
    cx: pos.x,
    cy: pos.y,
  };
}

// The force layout optimizes for edge lengths, not label clearance, so two
// nodes can still settle with overlapping label boxes. Resolve that directly:
// each pass, accumulate a push per node along the axis of least penetration
// (minimum-translation vector) for every overlapping box pair, then apply all
// pushes at once. Crucially, positions are NOT clamped to the canvas mid-pass
// — hard-clamping during resolution gridlocks nodes against the padding and
// leaves overlaps unresolved (measured: dense clusters clear ~2x better with
// a final clamp instead). A weak pull toward center keeps things from
// drifting off; the real clamp happens once at the end.
function enforceMinSpacing(nodes, positions) {
  const n = nodes.length;
  if (n < 2) return;

  const MARGIN = n > 24 ? 2 : 6; // tighten breathing room only when crowded

  for (let pass = 0; pass < 300; pass++) {
    const boxes = nodes.map((node) => _nodeBox(node, positions.get(node.id), n));
    const disp = nodes.map(() => ({ x: 0, y: 0 }));
    let any = false;

    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const a = boxes[i];
        const b = boxes[j];
        const interX = Math.min(a.right, b.right) - Math.max(a.left, b.left) + MARGIN;
        const interY = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) + MARGIN;
        if (interX <= 0 || interY <= 0) continue;

        any = true;
        if (interX < interY) {
          const dir = b.cx - a.cx >= 0 ? 1 : -1;
          const shift = interX / 2;
          disp[i].x -= dir * shift;
          disp[j].x += dir * shift;
        } else {
          const dir = b.cy - a.cy >= 0 ? 1 : -1;
          const shift = interY / 2;
          disp[i].y -= dir * shift;
          disp[j].y += dir * shift;
        }
      }
    }
    if (!any) break;

    for (let i = 0; i < n; i++) {
      const p = positions.get(nodes[i].id);
      p.x += disp[i].x + (CANVAS_WIDTH / 2 - p.x) * 0.002;
      p.y += disp[i].y + (CANVAS_HEIGHT / 2 - p.y) * 0.002;
    }
  }

  for (const node of nodes) {
    const p = positions.get(node.id);
    p.x = _clampX(p.x);
    p.y = _clampY(p.y);
  }
}

function nodeRadius(node) {
  if (node.is_leaf) return 14;
  return 20 + Math.min(16, Math.sqrt(node.file_count) * 3);
}

function nodeLabel(node, clusterSize = 1) {
  const name = node.id.split('/').pop();
  // Dense clusters put nodes closer together, so labels need to be shorter
  // to have any chance of not overlapping their neighbors.
  const maxLen = clusterSize > 30 ? 6 : clusterSize > 24 ? 8 : clusterSize > 10 ? 12 : 16;
  return name.length > maxLen ? `${name.slice(0, maxLen - 2)}…` : name;
}

const ARROW_MARKERS = [
  { id: 'arrow-imports', className: 'graph-arrowhead-imports' },
  { id: 'arrow-calls', className: 'graph-arrowhead-calls' },
  { id: 'arrow-api', className: 'graph-arrowhead-api' },
  { id: 'arrow-default', className: 'graph-arrowhead-default' },
];

function GraphCanvas({ clusterData, onSelectFolder, onSelectFile, selectedPath, onHover, onMove, onLeave }) {
  const layout = useMemo(
    () => computeLayout(clusterData.nodes, clusterData.edges),
    [clusterData]
  );

  const clusterSize = clusterData.nodes.length;
  const radiusById = useMemo(() => {
    const map = new Map();
    clusterData.nodes.forEach((node) => map.set(node.id, nodeRadius(node)));
    return map;
  }, [clusterData]);

  return (
    <svg
      className="graph-canvas"
      viewBox={`0 0 ${CANVAS_WIDTH} ${CANVAS_HEIGHT}`}
      role="img"
      aria-label="Code graph for the current folder level"
    >
      <defs>
        {ARROW_MARKERS.map((m) => (
          <marker
            key={m.id}
            id={m.id}
            viewBox="0 0 10 10"
            refX="8"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto-start-reverse"
          >
            <path d="M 0 0 L 10 5 L 0 10 z" className={m.className} />
          </marker>
        ))}
      </defs>

      {clusterData.edges.map((edge, i) => {
        const a = layout.get(edge.source);
        const b = layout.get(edge.target);
        if (!a || !b) return null;
        // Pull the endpoint back to the edge of the target circle so the
        // arrowhead marker is visible instead of hiding under the node.
        const targetR = radiusById.get(edge.target) || 0;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const dist = Math.sqrt(dx * dx + dy * dy) || 1;
        const x2 = b.x - (dx / dist) * (targetR + 2);
        const y2 = b.y - (dy / dist) * (targetR + 2);
        const style = edgeStyleFor(edge);
        const tooltip = {
          kind: 'edge',
          title: `${edge.source} → ${edge.target}`,
          rows: [`${relationSummary(edge)}`, `${edge.count} connection${edge.count === 1 ? '' : 's'}`],
        };
        return (
          <line
            key={`${edge.source}->${edge.target}-${i}`}
            className={`graph-edge-line ${style.className}`}
            x1={a.x}
            y1={a.y}
            x2={x2}
            y2={y2}
            strokeWidth={Math.min(6, 1 + edge.count)}
            markerEnd={`url(#${style.marker})`}
            onMouseEnter={(e) => onHover(e, tooltip)}
            onMouseMove={onMove}
            onMouseLeave={onLeave}
          />
        );
      })}

      {clusterData.nodes.map((node) => {
        const pos = layout.get(node.id);
        if (!pos) return null;
        const r = nodeRadius(node);
        const isSelected = selectedPath === node.id;
        const kindLabel = node.is_leaf ? (node.type || 'file') : 'folder';
        const tooltip = {
          kind: 'node',
          title: node.id,
          rows: [
            node.is_leaf ? `File · ${kindLabel}` : `Folder · ${node.file_count} file${node.file_count === 1 ? '' : 's'}`,
            node.has_error ? '⚠ contains parse errors' : null,
            node.is_leaf ? 'Click to view code & connections' : 'Click to drill in',
          ].filter(Boolean),
        };

        return (
          <g
            key={node.id}
            className={`graph-node ${node.is_leaf ? 'graph-node-file' : 'graph-node-folder'} ${isSelected ? 'selected' : ''} ${node.has_error ? 'has-error' : ''}`}
            transform={`translate(${pos.x}, ${pos.y})`}
            onClick={() => (node.is_leaf ? onSelectFile(node.id) : onSelectFolder(node.id))}
            onMouseEnter={(e) => onHover(e, tooltip)}
            onMouseMove={onMove}
            onMouseLeave={onLeave}
          >
            <circle r={r} className="graph-node-circle" />
            {!node.is_leaf && (
              <circle r={r - 4} className="graph-node-inner-ring" />
            )}
            {node.has_error && (
              <text className="graph-node-error-icon" x={r - 4} y={-r + 4} textAnchor="middle">
                ⚠
              </text>
            )}
            <text className="graph-node-label" y={r + 15} textAnchor="middle">
              {nodeLabel(node, clusterSize)}
            </text>
            {!node.is_leaf && (
              <text className="graph-node-count" textAnchor="middle" y={4}>
                {node.file_count}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

function LegendEdge({ className }) {
  return (
    <svg className="graph-legend-arrow" viewBox="0 0 26 8" width="26" height="8" aria-hidden="true">
      <line x1="0" y1="4" x2="26" y2="4" className={`graph-edge-line ${className}`} strokeWidth="2" />
    </svg>
  );
}

function GraphLegend() {
  return (
    <div className="graph-legend">
      <div className="graph-legend-group">
        <span className="graph-legend-item">
          <span className="graph-legend-swatch graph-legend-swatch-folder" /> Folder
        </span>
        <span className="graph-legend-item">
          <span className="graph-legend-swatch graph-legend-swatch-file" /> File
        </span>
        <span className="graph-legend-item">
          <span className="graph-legend-swatch graph-legend-swatch-error">⚠</span> Parse error
        </span>
      </div>
      <div className="graph-legend-group">
        <span className="graph-legend-item"><LegendEdge className="graph-edge-imports" /> Imports</span>
        <span className="graph-legend-item"><LegendEdge className="graph-edge-calls" /> Calls</span>
        <span className="graph-legend-item"><LegendEdge className="graph-edge-api" /> API call</span>
      </div>
    </div>
  );
}

function Breadcrumb({ currentPath, onNavigate }) {
  const segments = currentPath ? currentPath.split('/') : [];

  return (
    <div className="graph-breadcrumb">
      <button
        type="button"
        className="graph-breadcrumb-segment"
        onClick={() => onNavigate('')}
        disabled={segments.length === 0}
      >
        root
      </button>
      {segments.map((seg, i) => {
        const path = segments.slice(0, i + 1).join('/');
        const isLast = i === segments.length - 1;
        return (
          <span key={path} className="graph-breadcrumb-item">
            <span className="graph-breadcrumb-sep">/</span>
            <button
              type="button"
              className="graph-breadcrumb-segment"
              onClick={() => onNavigate(path)}
              disabled={isLast}
            >
              {seg}
            </button>
          </span>
        );
      })}
    </div>
  );
}

function DetailPanel({ jobId, selectedPath, onJumpTo }) {
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!selectedPath) return;
    setLoading(true);
    setError('');
    setDetail(null);

    getGraphNode(jobId, selectedPath)
      .then((data) => setDetail(data))
      .catch((err) => setError(err.message || 'Failed to load node detail'))
      .finally(() => setLoading(false));
  }, [jobId, selectedPath]);

  if (!selectedPath) {
    return (
      <div className="graph-detail-panel graph-detail-empty">
        <p className="text-secondary text-sm">Click a folder to drill in, or a file to inspect its connections and view its code.</p>
      </div>
    );
  }

  return (
    <div className="graph-detail-panel">
      <h4 className="graph-detail-path font-mono">{selectedPath}</h4>

      {loading && <p className="text-secondary text-sm">Loading...</p>}
      {error && <p className="graph-detail-error">{error}</p>}

      {detail && (
        <>
          <div className="graph-detail-meta">
            <span className="tech-tag">{detail.attrs?.type || 'unknown'}</span>
            {detail.attrs?.error && <span className="tech-tag graph-detail-error-tag">parse error</span>}
          </div>

          {detail.attrs?.error && detail.attrs?.error_messages?.length > 0 && (
            <ul className="graph-detail-error-list">
              {detail.attrs.error_messages.map((msg, i) => (
                <li key={i}>{msg}</li>
              ))}
            </ul>
          )}

          <div className="graph-detail-section">
            <h5>Evidence</h5>
            {detail.evidence?.length > 0 ? (
              <ul className="graph-evidence-list">
                {detail.evidence.map((sentence, i) => (
                  <li key={i}>{sentence}</li>
                ))}
              </ul>
            ) : (
              <p className="text-secondary text-sm">No connections found for this file.</p>
            )}
          </div>

          {detail.connections?.length > 0 && (
            <div className="graph-detail-section">
              <h5>Connections ({detail.connections.length})</h5>
              <ul className="graph-connections-list">
                {detail.connections.map((conn, i) => (
                  <li key={i}>
                    <button
                      type="button"
                      className="graph-connection-chip"
                      onClick={() => onJumpTo(conn.node)}
                    >
                      <span className="graph-connection-direction">
                        {conn.direction === 'out' ? '→' : '←'}
                      </span>
                      <span className="font-mono">{conn.node}</span>
                      <span className="graph-connection-relation">{conn.relation}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </div>
  );
}

export default function GraphExplorer({ jobId, owner, repo }) {
  const [currentPath, setCurrentPath] = useState('');
  const [clusterData, setClusterData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedPath, setSelectedPath] = useState(null);
  const [viewingFile, setViewingFile] = useState(null);
  const [fileLoadError, setFileLoadError] = useState('');
  const [tooltip, setTooltip] = useState(null);
  const canvasWrapRef = useRef(null);

  const handleHover = useCallback((event, content) => {
    const wrap = canvasWrapRef.current;
    if (!wrap) return;
    const rect = wrap.getBoundingClientRect();
    setTooltip({ ...content, x: event.clientX - rect.left, y: event.clientY - rect.top });
  }, []);

  const handleMove = useCallback((event) => {
    const wrap = canvasWrapRef.current;
    if (!wrap) return;
    const rect = wrap.getBoundingClientRect();
    setTooltip((prev) => (prev ? { ...prev, x: event.clientX - rect.left, y: event.clientY - rect.top } : prev));
  }, []);

  const handleLeave = useCallback(() => setTooltip(null), []);

  useEffect(() => {
    if (!jobId) return;
    setLoading(true);
    setError('');

    setTooltip(null);
    getGraphCluster(jobId, currentPath)
      .then((data) => setClusterData(data))
      .catch((err) => setError(err.message || 'Failed to load code graph'))
      .finally(() => setLoading(false));
  }, [jobId, currentPath]);

  const handleSelectFolder = useCallback((folderPath) => {
    setCurrentPath(folderPath);
    setSelectedPath(null);
    setFileLoadError('');
  }, []);

  const handleSelectFile = useCallback(
    (filePath) => {
      setSelectedPath(filePath);
      setFileLoadError('');
      getGraphFile(jobId, filePath)
        .then((data) => setViewingFile(data))
        .catch((err) => setFileLoadError(err.message || 'Failed to load file content'));
    },
    [jobId]
  );

  // A connection can point anywhere in the repo, not just the current
  // cluster view — jump by drilling into its immediate parent folder (which
  // will render it as a visible leaf node) and selecting it there.
  const handleJumpTo = useCallback(
    (targetPath) => {
      const parts = targetPath.split('/');
      const parentPath = parts.slice(0, -1).join('/');
      setCurrentPath(parentPath);
      handleSelectFile(targetPath);
    },
    [handleSelectFile]
  );

  if (loading) {
    return (
      <div className="graph-explorer-container">
        <p className="text-secondary text-sm graph-explorer-loading">Loading code graph...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="graph-explorer-container">
        <p className="graph-detail-error">{error}</p>
      </div>
    );
  }

  return (
    <div className="graph-explorer-container">
      <div className="graph-explorer-header">
        <div className="graph-explorer-title">
          <h3><IconGitBranch /> Code Graph</h3>
          <p className="text-secondary text-sm">Click a folder to drill in, click a file to view its code and connections</p>
        </div>
      </div>

      <Breadcrumb
        currentPath={currentPath}
        onNavigate={(path) => {
          setCurrentPath(path);
          setSelectedPath(null);
          setFileLoadError('');
        }}
      />

      <GraphLegend />

      <div className="graph-explorer-body">
        <div className="graph-canvas-wrap" ref={canvasWrapRef}>
          {clusterData?.nodes?.length > 0 ? (
            <GraphCanvas
              clusterData={clusterData}
              onSelectFolder={handleSelectFolder}
              onSelectFile={handleSelectFile}
              selectedPath={selectedPath}
              onHover={handleHover}
              onMove={handleMove}
              onLeave={handleLeave}
            />
          ) : (
            <div className="empty-tree">No files at this level.</div>
          )}

          {tooltip && (
            <div
              className="graph-tooltip"
              style={{ left: tooltip.x, top: tooltip.y }}
              role="tooltip"
            >
              <div className="graph-tooltip-title">{tooltip.title}</div>
              {tooltip.rows.map((row, i) => (
                <div key={i} className="graph-tooltip-row">{row}</div>
              ))}
            </div>
          )}
        </div>

        <DetailPanel jobId={jobId} selectedPath={selectedPath} onJumpTo={handleJumpTo} />
      </div>

      {fileLoadError && <p className="graph-detail-error">{fileLoadError}</p>}

      {viewingFile && (
        <CodeViewerModal
          file={viewingFile}
          owner={owner}
          repo={repo}
          onClose={() => setViewingFile(null)}
        />
      )}
    </div>
  );
}
