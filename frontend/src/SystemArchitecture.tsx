import React, { useMemo, useState } from 'react';
import dagre from '@dagrejs/dagre';
import {
  ReactFlow,
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  MarkerType,
  Position,
  useNodesState,
  type Node,
  type Edge,
} from '@xyflow/react';
import * as Tabs from '@radix-ui/react-tabs';
import {
  Monitor,
  Server,
  Workflow,
  Database,
  Cloud,
  ArrowRight,
  Maximize2,
  Minimize2,
  FileCode2,
  Link2,
  Network,
  Search,
  ExternalLink,
  Info,
  Layers3,
  Download,
  AlertTriangle,
  RefreshCw,
  Unlink,
  HelpCircle,
} from 'lucide-react';
import '@xyflow/react/dist/style.css';
import './architecture.css';

type Evidence = { file: string; line: number | null; description: string };
type HandlerCall = { target_file: string; symbol: string; line: number };
type Route = {
  handler_calls?: HandlerCall[];
  file: string;
  line: number;
  method: string;
  path: string;
  handler: string;
  registered_by: string | null;
  registration_line: number | null;
};
type UnresolvedDep = {
  file: string;
  line: number;
  target: string;
  language: string;
  status: 'unknown';
  reason: string;
};
type CircularDependency = {
  kind: 'file' | 'component';
  nodes: string[];
  labels: string[];
  length: number;
  evidence: { file: string; line: number; target: string }[];
};
type DisconnectedComponent = {
  id: string;
  label: string;
  layer: string;
  files: string[];
  reason: string;
};
type Component = {
  id: string;
  label: string;
  layer: string;
  detail: string;
  files: string[];
  file_count: number;
  evidence_kind: string;
  component_type?: string | null;
  basis?: 'direct' | 'inferred';
  symbols?: string[];
  routes: Route[];
  unknown_dependencies?: UnresolvedDep[];
};
type Relation = {
  source: string;
  target: string;
  kind: string;
  basis?: 'direct' | 'inferred';
  count: number;
  evidence: Evidence[];
};
type Request = {
  handler?: string;
  handler_calls?: HandlerCall[];
  file: string;
  line: number;
  method: string;
  path: string;
  target_file: string;
  target_line: number;
};
export type SystemArchitecture = {
  version: number;
  layers: { id: string; label: string }[];
  nodes: Component[];
  edges: Relation[];
  edge_count: number;
  requests: Request[];
  unmatched_requests: {
    file: string;
    line: number;
    reason: string;
    method?: string;
    path?: string;
  }[];
  routes: Route[];
  unresolved_dependencies?: UnresolvedDep[];
  circular_dependencies?: CircularDependency[];
  disconnected_components?: DisconnectedComponent[];
  analysis?: {
    parsers?: { python?: string; js_ts?: string };
    graph_engine?: string;
    file_nodes?: number;
    file_edges?: number;
    cycle_count?: number;
    unknown_count?: number;
    disconnected_count?: number;
  };
  architecture_changes?: {
    coverage_complete: boolean;
    added_routes: { method: string; path: string; file: string }[];
    removed_routes: { method: string; path: string; file: string }[];
    added_components: string[];
    removed_components: string[];
    added_integrations?: string[];
    removed_integrations?: string[];
    added_cycles?: CircularDependency[];
    resolved_cycles?: CircularDependency[];
    added_unknown_dependencies?: UnresolvedDep[];
    resolved_unknown_dependencies?: UnresolvedDep[];
    added_relationships: number;
    removed_relationships: number | null;
    scope: string;
  };
  summary: string;
  method: string;
  extra_html_files: number;
};

type LayoutMode = 'layered' | 'hierarchy';
type GraphMode = 'essential' | 'all';

const NODE_W = 246;
const NODE_H = 104;

const palette: Record<
  string,
  { bg: string; border: string; fg: string; icon: typeof Monitor }
> = {
  client: { bg: '#eaf4ff', border: '#a5c8e8', fg: '#2b6eac', icon: Monitor },
  api: { bg: '#eaf5f6', border: '#a4ced3', fg: '#247b83', icon: Server },
  service: { bg: '#f1f0fc', border: '#cbc6e8', fg: '#62549a', icon: Workflow },
  data: { bg: '#eaf6ef', border: '#b3d9c2', fg: '#26765c', icon: Database },
  external: { bg: '#fff5e6', border: '#e5cfa6', fg: '#926c30', icon: Cloud },
};

const edgeColor: Record<string, string> = {
  HTTP: '#267db8',
  calls: '#268d7c',
  renders: '#7c52b5',
  'registers routes': '#6d77bd',
  'registers middleware': '#8264b5',
  'uses client': '#489578',
  imports: '#94a6b5',
  'serves assets': '#ae8a53',
};

function Source({
  repo,
  sha,
  file,
  line,
}: {
  repo: string;
  sha: string;
  file: string;
  line?: number | null;
}) {
  const href =
    'https://github.com/' +
    repo +
    '/blob/' +
    sha +
    '/' +
    file.split('/').map(encodeURIComponent).join('/') +
    (line ? '#L' + line : '');
  return (
    <a className="arch-source" href={href} target="_blank" rel="noreferrer">
      <FileCode2 size={14} />
      <code>
        {file}
        {line ? ':' + line : ''}
      </code>
      <ExternalLink size={12} />
    </a>
  );
}

function downloadBlob(name: string, content: Blob | string, mime?: string) {
  const blob =
    content instanceof Blob ? content : new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function escapeXml(s: string) {
  return s
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
}

type PositionedBox = {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
  node: Component;
};
type LayerBox = {
  id: string;
  label: string;
  index: number;
  count: number;
  x: number;
  y: number;
  w: number;
  h: number;
};

function computeLayout(
  layers: { id: string; label: string }[],
  compNodes: Component[],
  groupedEdges: { id: string; source: string; target: string }[],
  layoutMode: LayoutMode
): { positions: Map<string, { x: number; y: number }>; layerBoxes: LayerBox[] } {
  const positions = new Map<string, { x: number; y: number }>();
  const layerBoxes: LayerBox[] = [];
  if (!compNodes.length) return { positions, layerBoxes };

  const nodeIds = new Set(compNodes.map((n) => n.id));
  const globalG = new dagre.graphlib.Graph();
  globalG.setGraph({
    rankdir: 'LR',
    acyclicer: 'greedy',
    nodesep: 34,
    ranksep: 96,
    edgesep: 18,
  });
  globalG.setDefaultEdgeLabel(() => ({}));
  for (const n of compNodes) {
    globalG.setNode(n.id, { width: NODE_W, height: NODE_H });
  }
  for (const e of groupedEdges) {
    if (nodeIds.has(e.source) && nodeIds.has(e.target) && e.source !== e.target) {
      globalG.setEdge(e.source, e.target);
    }
  }
  dagre.layout(globalG);

  if (layoutMode === 'hierarchy') {
    for (const n of compNodes) {
      const pos = globalG.node(n.id);
      positions.set(n.id, { x: pos.x - NODE_W / 2, y: pos.y - NODE_H / 2 });
    }
    return { positions, layerBoxes };
  }

  // Layer-partitioned Dagre layout: preserve left-to-right architectural layers while
  // using Dagre to minimize crossings and lay out intra-layer sub-chains cleanly.
  const PAD_X = 24;
  const HEAD_H = 44;
  const PAD_Y = 22;
  const LAYER_GAP = 54;
  const ROW_GAP = 24;

  const layerLayouts: {
    layer: { id: string; label: string };
    index: number;
    rel: Map<string, { x: number; y: number }>;
    w: number;
    h: number;
    count: number;
  }[] = [];

  layers.forEach((layer, idx) => {
    const members = compNodes.filter((n) => n.layer === layer.id);
    if (!members.length) return;
    const memberSet = new Set(members.map((m) => m.id));
    const internalEdges = groupedEdges.filter(
      (e) => memberSet.has(e.source) && memberSet.has(e.target) && e.source !== e.target
    );

    const rel = new Map<string, { x: number; y: number }>();
    if (internalEdges.length > 0) {
      const subG = new dagre.graphlib.Graph();
      subG.setGraph({
        rankdir: 'LR',
        acyclicer: 'greedy',
        nodesep: 26,
        ranksep: 62,
        edgesep: 14,
      });
      subG.setDefaultEdgeLabel(() => ({}));
      const sorted = [...members].sort(
        (a, b) => (globalG.node(a.id)?.y ?? 0) - (globalG.node(b.id)?.y ?? 0)
      );
      for (const m of sorted) {
        subG.setNode(m.id, { width: NODE_W, height: NODE_H });
      }
      for (const e of internalEdges) {
        subG.setEdge(e.source, e.target);
      }
      dagre.layout(subG);

      let minX = Infinity;
      let minY = Infinity;
      let maxX = -Infinity;
      let maxY = -Infinity;
      for (const m of sorted) {
        const p = subG.node(m.id);
        const lx = p.x - NODE_W / 2;
        const ly = p.y - NODE_H / 2;
        minX = Math.min(minX, lx);
        minY = Math.min(minY, ly);
        maxX = Math.max(maxX, lx + NODE_W);
        maxY = Math.max(maxY, ly + NODE_H);
        rel.set(m.id, { x: lx, y: ly });
      }
      for (const m of sorted) {
        const p = rel.get(m.id)!;
        rel.set(m.id, {
          x: p.x - minX + PAD_X,
          y: p.y - minY + HEAD_H + PAD_Y,
        });
      }
      layerLayouts.push({
        layer,
        index: idx,
        rel,
        w: maxX - minX + PAD_X * 2,
        h: maxY - minY + HEAD_H + PAD_Y * 2,
        count: members.length,
      });
    } else {
      const sorted = [...members].sort(
        (a, b) => (globalG.node(a.id)?.y ?? 0) - (globalG.node(b.id)?.y ?? 0)
      );
      const cols = sorted.length > 8 ? 2 : 1;
      const rows = Math.ceil(sorted.length / cols);
      sorted.forEach((m, k) => {
        const col = Math.floor(k / rows);
        const row = k % rows;
        rel.set(m.id, {
          x: PAD_X + col * (NODE_W + 28),
          y: HEAD_H + PAD_Y + row * (NODE_H + ROW_GAP),
        });
      });
      layerLayouts.push({
        layer,
        index: idx,
        rel,
        w: PAD_X * 2 + cols * NODE_W + (cols - 1) * 28,
        h: HEAD_H + PAD_Y * 2 + rows * NODE_H + (rows - 1) * ROW_GAP,
        count: members.length,
      });
    }
  });

  const maxH = Math.max(180, ...layerLayouts.map((l) => l.h));
  let curX = 0;
  for (const item of layerLayouts) {
    const topY = Math.round((maxH - item.h) / 2);
    layerBoxes.push({
      id: 'layer-' + item.layer.id,
      label: item.layer.label,
      index: item.index,
      count: item.count,
      x: curX,
      y: topY,
      w: item.w,
      h: item.h,
    });
    for (const [nid, p] of item.rel.entries()) {
      positions.set(nid, { x: curX + p.x, y: topY + p.y });
    }
    curX += item.w + LAYER_GAP;
  }
  return { positions, layerBoxes };
}

function buildStandaloneSvg(
  boxes: PositionedBox[],
  layerBoxes: LayerBox[],
  edges: {
    source: string;
    target: string;
    label: string;
    color: string;
    dashed: boolean;
  }[]
): { svg: string; width: number; height: number } {
  const posMap = new Map(boxes.map((b) => [b.id, b]));
  let minX = 0;
  let minY = 0;
  let maxX = 800;
  let maxY = 400;
  const allRects = [
    ...boxes.map((b) => ({ x: b.x, y: b.y, w: b.w, h: b.h })),
    ...layerBoxes.map((l) => ({ x: l.x, y: l.y, w: l.w, h: l.h })),
  ];
  if (allRects.length) {
    minX = Math.min(...allRects.map((r) => r.x)) - 28;
    minY = Math.min(...allRects.map((r) => r.y)) - 28;
    maxX = Math.max(...allRects.map((r) => r.x + r.w)) + 28;
    maxY = Math.max(...allRects.map((r) => r.y + r.h)) + 28;
  }
  const width = Math.max(400, Math.round(maxX - minX));
  const height = Math.max(240, Math.round(maxY - minY));

  const layersSvg = layerBoxes
    .map(
      (l) =>
        `<g><rect x="${l.x - minX}" y="${l.y - minY}" width="${l.w}" height="${l.h}" rx="14" fill="#f4f9fc" stroke="#c8dae4" stroke-dasharray="6 4"/>` +
        `<text x="${l.x - minX + 14}" y="${l.y - minY + 25}" font-family="system-ui, sans-serif" font-size="11" font-weight="700" fill="#4b687d">${escapeXml(
          String(l.index + 1).padStart(2, '0') + ' / ' + l.label + ' (' + l.count + ')'
        )}</text></g>`
    )
    .join('');

  const edgesSvg = edges
    .map((e, i) => {
      const s = posMap.get(e.source);
      const t = posMap.get(e.target);
      if (!s || !t) return '';
      const x1 = s.x + s.w - minX;
      const y1 = s.y + s.h / 2 - minY;
      const x2 = t.x - minX;
      const y2 = t.y + t.h / 2 - minY;
      const dx = Math.max(45, Math.abs(x2 - x1) * 0.45);
      const path =
        x2 >= x1
          ? `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`
          : `M ${s.x + s.w / 2 - minX} ${s.y - minY} C ${s.x + s.w / 2 - minX} ${
              Math.min(s.y, t.y) - minY - 60
            }, ${t.x + t.w / 2 - minX} ${Math.min(s.y, t.y) - minY - 60}, ${
              t.x + t.w / 2 - minX
            } ${t.y - minY}`;
      const mx = (x1 + x2) / 2;
      const my = x2 >= x1 ? (y1 + y2) / 2 - 5 : Math.min(s.y, t.y) - minY - 46;
      return (
        `<g><path d="${path}" fill="none" stroke="${e.color}" stroke-width="1.8" ${
          e.dashed ? 'stroke-dasharray="5 4"' : ''
        } marker-end="url(#arrow-${i})"/>` +
        `<text x="${mx}" y="${my}" text-anchor="middle" font-family="system-ui, sans-serif" font-size="10" font-weight="600" fill="#496579">${escapeXml(
          e.label
        )}</text></g>`
      );
    })
    .join('');

  const markers = edges
    .map(
      (e, i) =>
        `<marker id="arrow-${i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="${e.color}"/></marker>`
    )
    .join('');

  const nodesSvg = boxes
    .map((b) => {
      const p = palette[b.node.layer] || palette.service;
      return (
        `<g><rect x="${b.x - minX}" y="${b.y - minY}" width="${b.w}" height="${b.h}" rx="12" fill="#ffffff" stroke="${p.border}" stroke-width="1.5"/>` +
        `<rect x="${b.x - minX + 12}" y="${b.y - minY + 14}" width="10" height="${b.h - 28}" rx="4" fill="${p.bg}"/>` +
        `<text x="${b.x - minX + 32}" y="${b.y - minY + 34}" font-family="system-ui, sans-serif" font-size="13" font-weight="700" fill="#1e3c54">${escapeXml(
          b.node.label.slice(0, 30)
        )}</text>` +
        `<text x="${b.x - minX + 32}" y="${b.y - minY + 54}" font-family="system-ui, sans-serif" font-size="11" fill="#5c7588">${escapeXml(
          b.node.detail.slice(0, 34)
        )}</text>` +
        `<text x="${b.x - minX + 32}" y="${b.y - minY + 74}" font-family="system-ui, sans-serif" font-size="10" fill="#6f8799">${escapeXml(
          b.node.evidence_kind.slice(0, 34)
        )}</text></g>`
      );
    })
    .join('');

  const svg = `<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"><defs>${markers}</defs><rect width="100%" height="100%" fill="#ffffff"/>${layersSvg}${edgesSvg}${nodesSvg}</svg>`;
  return { svg, width, height };
}

function FlowCanvas({
  system,
  graphMode,
  layoutMode,
  activeLayers,
  kindFilter,
  searchQuery,
  hideIsolated,
  onPick,
  selected,
  large,
  onLayoutSnapshot,
}: {
  system: SystemArchitecture;
  graphMode: GraphMode;
  layoutMode: LayoutMode;
  activeLayers: Set<string>;
  kindFilter: string;
  searchQuery: string;
  hideIsolated: boolean;
  onPick: (v: { node?: string; relations?: Relation[] }) => void;
  selected: string;
  large: boolean;
  onLayoutSnapshot: (snap: {
    boxes: PositionedBox[];
    layerBoxes: LayerBox[];
    edges: {
      source: string;
      target: string;
      label: string;
      color: string;
      dashed: boolean;
    }[];
  }) => void;
}) {
  const cycleNodeSet = useMemo(() => {
    const s = new Set<string>();
    for (const c of system.circular_dependencies || []) {
      if (c.kind === 'component') {
        for (const nid of c.nodes) s.add(nid);
      }
    }
    return s;
  }, [system.circular_dependencies]);

  const cycleEdgePairs = useMemo(() => {
    const s = new Set<string>();
    for (const c of system.circular_dependencies || []) {
      if (c.kind === 'component' && c.nodes.length > 1) {
        for (let i = 0; i < c.nodes.length; i++) {
          const u = c.nodes[i];
          const v = c.nodes[(i + 1) % c.nodes.length];
          s.add(u + '|' + v);
        }
      }
    }
    return s;
  }, [system.circular_dependencies]);

  const disconnectedSet = useMemo(
    () => new Set((system.disconnected_components || []).map((d) => d.id)),
    [system.disconnected_components]
  );

  const { nodes: initial, edges, relationMap, snapshot } = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    const visibleComps = system.nodes.filter((n) => {
      if (!activeLayers.has(n.layer)) return false;
      if (hideIsolated && disconnectedSet.has(n.id) && n.id !== selected) return false;
      if (query) {
        const hay = [
          n.label,
          n.layer,
          n.component_type || '',
          ...n.files,
          ...(n.symbols || []),
          ...n.routes.map((r) => r.path),
        ]
          .join(' ')
          .toLowerCase();
        if (!hay.includes(query) && n.id !== selected) return false;
      }
      return true;
    });
    const visibleCompIds = new Set(visibleComps.map((n) => n.id));

    const visibleRelations = system.edges.filter((e) => {
      if (!visibleCompIds.has(e.source) || !visibleCompIds.has(e.target)) return false;
      if (graphMode === 'essential' && e.kind === 'imports') return false;
      if (kindFilter === 'cycles') return cycleEdgePairs.has(e.source + '|' + e.target);
      if (kindFilter !== 'all' && e.kind !== kindFilter) return false;
      return true;
    });

    const grouped = new Map<string, Relation[]>();
    for (const e of visibleRelations) {
      const k = e.source + '|' + e.target;
      grouped.set(k, [...(grouped.get(k) || []), e]);
    }
    const groupedSpecs = Array.from(grouped.entries()).map(([k, rs], i) => ({
      id: 'relation-' + i,
      key: k,
      source: rs[0].source,
      target: rs[0].target,
      relations: rs,
    }));

    const { positions, layerBoxes } = computeLayout(
      system.layers,
      visibleComps,
      groupedSpecs,
      layoutMode
    );

    const neighborIds = new Set<string>();
    if (selected) {
      neighborIds.add(selected);
      for (const g of groupedSpecs) {
        if (g.source === selected) neighborIds.add(g.target);
        if (g.target === selected) neighborIds.add(g.source);
      }
    }

    const rfNodes: Node[] = [];
    for (const lb of layerBoxes) {
      rfNodes.push({
        id: lb.id,
        position: { x: lb.x, y: lb.y },
        zIndex: -1,
        selectable: false,
        draggable: false,
        focusable: false,
        data: {
          label: (
            <div className="arch-layer-box-head">
              <span>
                {String(lb.index + 1).padStart(2, '0')} / {lb.label}
              </span>
              <span>{lb.count}</span>
            </div>
          ),
        },
        style: {
          width: lb.w,
          height: lb.h,
          padding: 0,
          background: 'rgba(244, 249, 252, 0.72)',
          border: '1px dashed #c8dae4',
          borderRadius: 16,
          pointerEvents: 'none',
        },
      });
    }

    const boxes: PositionedBox[] = [];
    for (const n of visibleComps) {
      const pos = positions.get(n.id) || { x: 0, y: 0 };
      const p = palette[n.layer] || palette.service;
      const Icon = p.icon;
      const inCycle = cycleNodeSet.has(n.id);
      const unknownCount = n.unknown_dependencies?.length || 0;
      const isIsolated = disconnectedSet.has(n.id);
      const dimmed = Boolean(selected && !neighborIds.has(n.id));
      boxes.push({ id: n.id, x: pos.x, y: pos.y, w: NODE_W, h: NODE_H, node: n });

      rfNodes.push({
        id: n.id,
        position: pos,
        sourcePosition: Position.Right,
        targetPosition: Position.Left,
        data: {
          label: (
            <div className="arch-node-card">
              <div className="arch-node-label">
                <span
                  className="arch-node-icon"
                  style={{ background: p.bg, color: p.fg }}
                >
                  <Icon size={20} />
                </span>
                <div>
                  <strong>{n.label}</strong>
                  <small>{n.detail}</small>
                </div>
              </div>
              <div className="arch-node-badges">
                {n.basis && (
                  <span className={'arch-badge ' + n.basis}>
                    {n.basis === 'direct' ? 'observed' : 'inferred'}
                  </span>
                )}
                {inCycle && (
                  <span className="arch-badge cycle">
                    <RefreshCw size={10} /> cycle
                  </span>
                )}
                {unknownCount > 0 && (
                  <span className="arch-badge unknown">
                    <HelpCircle size={10} /> {unknownCount} unknown
                  </span>
                )}
                {isIsolated && (
                  <span className="arch-badge isolated">
                    <Unlink size={10} /> isolated
                  </span>
                )}
              </div>
            </div>
          ),
        },
        style: {
          width: NODE_W,
          minHeight: NODE_H,
          padding: 12,
          textAlign: 'left',
          background: '#fff',
          border:
            n.id === selected
              ? '2px solid #276b9d'
              : inCycle
              ? '1.5px solid #e09f42'
              : '1px solid ' + p.border,
          borderRadius: 12,
          boxShadow:
            n.id === selected
              ? '0 6px 20px rgba(39, 107, 157, 0.22)'
              : '0 3px 12px #243d5210',
          opacity: dimmed ? 0.36 : 1,
          transition: 'opacity 0.16s, border-color 0.16s',
        },
      });
    }

    const rfEdges: Edge[] = [];
    const relationMap = new Map<string, Relation[]>();
    const svgEdges: {
      source: string;
      target: string;
      label: string;
      color: string;
      dashed: boolean;
    }[] = [];

    for (const g of groupedSpecs) {
      const rs = g.relations;
      const principal = rs[0];
      const isCycleEdge = cycleEdgePairs.has(g.key);
      const isInferred = rs.every(
        (r) => r.basis === 'inferred' || r.kind === 'serves assets'
      );
      const color = isCycleEdge
        ? '#d97706'
        : edgeColor[principal.kind] || '#8da2b4';
      const kindsLabel =
        (isCycleEdge ? '↻ ' : '') +
        rs.map((e) => e.kind).join(' · ') +
        (isInferred ? ' (inferred)' : '');
      const connectedToSelected =
        selected && (g.source === selected || g.target === selected);
      const dimmed = Boolean(selected && !connectedToSelected);
      const dashed = isInferred || principal.kind === 'imports';
      relationMap.set(g.id, rs);
      svgEdges.push({
        source: g.source,
        target: g.target,
        label: kindsLabel,
        color,
        dashed,
      });
      rfEdges.push({
        id: g.id,
        source: g.source,
        target: g.target,
        type: 'smoothstep',
        animated: isCycleEdge,
        label: kindsLabel,
        labelStyle: {
          fontSize: 10,
          fill: isCycleEdge ? '#9a4d06' : '#496579',
          fontWeight: 600,
          opacity: dimmed ? 0.3 : 1,
        },
        labelBgStyle: { fill: '#fff', fillOpacity: 0.96 },
        labelBgPadding: [5, 3],
        labelBgBorderRadius: 5,
        markerEnd: { type: MarkerType.ArrowClosed, color, width: 15, height: 15 },
        style: {
          stroke: color,
          strokeWidth: connectedToSelected
            ? 2.8
            : principal.kind === 'HTTP' || isCycleEdge
            ? 2.4
            : 1.65,
          strokeDasharray: dashed ? '5 4' : undefined,
          opacity: dimmed ? 0.22 : 1,
        },
      });
    }

    return {
      nodes: rfNodes,
      edges: rfEdges,
      relationMap,
      snapshot: { boxes, layerBoxes, edges: svgEdges },
    };
  }, [
    system,
    graphMode,
    layoutMode,
    activeLayers,
    kindFilter,
    searchQuery,
    hideIsolated,
    selected,
    cycleNodeSet,
    cycleEdgePairs,
    disconnectedSet,
  ]);

  React.useEffect(() => {
    onLayoutSnapshot(snapshot);
  }, [snapshot, onLayoutSnapshot]);

  const [nodes, setNodes, onNodesChange] = useNodesState(initial);
  React.useEffect(() => {
    setNodes(initial);
  }, [initial, setNodes]);

  return (
    <div className={'arch-canvas ' + (large ? 'expanded' : '')}>
      <ReactFlow
        nodes={nodes.map((n) => ({ ...n, selected: n.id === selected }))}
        edges={edges}
        onNodesChange={onNodesChange}
        onNodeClick={(_, n) => {
          if (!n.id.startsWith('layer-')) onPick({ node: n.id });
        }}
        onEdgeClick={(_, e) =>
          onPick({ relations: relationMap.get(e.id) || [] })
        }
        onPaneClick={() => onPick({})}
        nodesConnectable={false}
        elementsSelectable
        nodesDraggable
        fitView
        fitViewOptions={{ padding: 0.14, maxZoom: 1.08 }}
        minZoom={0.12}
        maxZoom={2.4}
        panOnScroll={false}
        colorMode="light"
        proOptions={{ hideAttribution: false }}
      >
        <Background
          variant={BackgroundVariant.Dots}
          gap={19}
          size={1}
          color="#d6e3eb"
        />
        <Controls showInteractive={false} />
        <MiniMap
          pannable
          zoomable
          nodeColor={(n) =>
            n.id.startsWith('layer-') ? '#eef4f8' : '#95bdcf'
          }
          maskColor="#e1e9ed88"
        />
      </ReactFlow>
    </div>
  );
}

export function SystemArchitectureView({
  system,
  repo,
  sha,
}: {
  system: SystemArchitecture;
  repo: string;
  sha: string;
}) {
  const [graphMode, setGraphMode] = useState<GraphMode>('essential');
  const [layoutMode, setLayoutMode] = useState<LayoutMode>('layered');
  const [large, setLarge] = useState(false);
  const [hideIsolated, setHideIsolated] = useState(false);
  const [kindFilter, setKindFilter] = useState('all');
  const [activeLayers, setActiveLayers] = useState<Set<string>>(
    () => new Set(system.layers.map((l) => l.id))
  );
  const [pick, setPick] = useState<{ node?: string; relations?: Relation[] }>(
    {}
  );
  const [query, setQuery] = useState('');
  const [componentQuery, setComponentQuery] = useState('');
  const [exportStatus, setExportStatus] = useState('');
  const layoutSnapshotRef = React.useRef<{
    boxes: PositionedBox[];
    layerBoxes: LayerBox[];
    edges: {
      source: string;
      target: string;
      label: string;
      color: string;
      dashed: boolean;
    }[];
  }>({ boxes: [], layerBoxes: [], edges: [] });

  React.useEffect(() => {
    setActiveLayers(new Set(system.layers.map((l) => l.id)));
    setPick({});
    setExportStatus('');
  }, [system]);

  const handleLayoutSnapshot = React.useCallback(
    (snap: {
      boxes: PositionedBox[];
      layerBoxes: LayerBox[];
      edges: {
        source: string;
        target: string;
        label: string;
        color: string;
        dashed: boolean;
      }[];
    }) => {
      layoutSnapshotRef.current = snap;
    },
    []
  );

  const toggleLayer = (id: string) => {
    setActiveLayers((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        if (next.size > 1) next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  const exportJson = () => {
    downloadBlob(
      'preflight-architecture.json',
      JSON.stringify(system, null, 2),
      'application/json'
    );
    setExportStatus('Exported JSON');
  };

  const exportSvg = () => {
    const { boxes, layerBoxes, edges } = layoutSnapshotRef.current;
    const { svg } = buildStandaloneSvg(boxes, layerBoxes, edges);
    downloadBlob('preflight-architecture.svg', svg, 'image/svg+xml');
    setExportStatus('Exported SVG');
  };

  const exportPng = () => {
    const { boxes, layerBoxes, edges } = layoutSnapshotRef.current;
    const { svg, width, height } = buildStandaloneSvg(boxes, layerBoxes, edges);
    const svgBlob = new Blob([svg], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(svgBlob);
    const img = new Image();
    img.onload = () => {
      // Bound raster memory even for unusually wide hierarchical graphs.
      const scale = Math.min(2, 8192 / width, 8192 / height, Math.sqrt(16000000 / (width * height)));
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.floor(width * scale));
      canvas.height = Math.max(1, Math.floor(height * scale));
      const ctx = canvas.getContext('2d');
      if (ctx) {
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.scale(scale, scale);
        ctx.drawImage(img, 0, 0);
        canvas.toBlob((blob) => {
          if (blob) {
            downloadBlob('preflight-architecture.png', blob);
            setExportStatus('Exported PNG');
          } else setExportStatus('PNG export unavailable in this browser');
        }, 'image/png');
      }
      URL.revokeObjectURL(url);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      setExportStatus('PNG export unavailable in this browser');
    };
    img.src = url;
  };

  const node = system.nodes.find((n) => n.id === pick.node);
  const related = node
    ? system.edges.filter((e) => e.source === node.id || e.target === node.id)
    : pick.relations || [];
  const name = (id: string) =>
    system.nodes.find((n) => n.id === id)?.label || id;
  const filtered = system.routes.filter((r) =>
    [r.path, r.method, r.file, r.handler]
      .join(' ')
      .toLowerCase()
      .includes(query.toLowerCase())
  );
  const matched = system.requests.filter((r) =>
    [r.path, r.method, r.file, r.target_file]
      .join(' ')
      .toLowerCase()
      .includes(query.toLowerCase())
  );

  const unresolved = system.unresolved_dependencies || [];
  const cycles = system.circular_dependencies || [];
  const disconnected = system.disconnected_components || [];
  const edgeKinds = useMemo(
    () => Array.from(new Set(system.edges.map((e) => e.kind))).sort(),
    [system.edges]
  );

  const nodeCycles = node
    ? cycles.filter((c) => c.kind === 'component' && c.nodes.includes(node.id))
    : [];

  return (
    <section className="panel arch-studio">
      <div className="pf-inline arch-heading">
        <div>
          <div className="eyebrow">
            <Layers3 size={15} /> SOURCE-EVIDENCED ARCHITECTURE
          </div>
          <h2>How this application is connected</h2>
          <p className="muted">{system.summary}</p>
        </div>
        <span className="pf-tag neutral">
          <Info size={13} /> Static source model
        </span>
      </div>

      <div className="arch-kpis-extended">
        <div>
          <strong>{system.nodes.length}</strong>
          <small>Components</small>
        </div>
        <div>
          <strong>{system.edge_count}</strong>
          <small>Observed relationships</small>
        </div>
        <div>
          <strong>{system.routes.length}</strong>
          <small>Route declarations</small>
        </div>
        <div>
          <strong>{system.requests.length}</strong>
          <small>Matched HTTP requests</small>
        </div>
        <div>
          <strong>{cycles.length}</strong>
          <small>Circular dependencies</small>
        </div>
        <div>
          <strong>{unresolved.length}</strong>
          <small>Unknown dependencies</small>
        </div>
      </div>

      <Tabs.Root defaultValue="graph">
        <Tabs.List className="ui-tablist" aria-label="Architecture views">
          <Tabs.Trigger value="graph" className="ui-tab">
            <Network size={16} /> System diagram
          </Tabs.Trigger>
          <Tabs.Trigger value="routes" className="ui-tab">
            <Server size={16} /> API contracts
          </Tabs.Trigger>
          <Tabs.Trigger value="diagnostics" className="ui-tab">
            <AlertTriangle size={16} /> Diagnostics & cycles (
            {cycles.length + unresolved.length + disconnected.length})
          </Tabs.Trigger>
          <Tabs.Trigger value="evidence" className="ui-tab">
            <FileCode2 size={16} /> Evidence inventory
          </Tabs.Trigger>
        </Tabs.List>

        <Tabs.Content value="graph" className="ui-tabcontent">
          <div className="arch-toolbar">
            <div>
              <h3>Application layers</h3>
              <small>
                Auto-positioned with hierarchical layout. Select any node or
                arrow to inspect exact source evidence.
              </small>
            </div>
            <div className="arch-toolbar-group">
              <div
                className="ui-segment"
                aria-label="Relationship visibility"
              >
                <button
                  aria-pressed={graphMode === 'essential'}
                  onClick={() => setGraphMode('essential')}
                >
                  Essential flow
                </button>
                <button
                  aria-pressed={graphMode === 'all'}
                  onClick={() => setGraphMode('all')}
                >
                  Detailed (all links)
                </button>
              </div>
              <div className="ui-segment" aria-label="Graph layout mode">
                <button
                  aria-pressed={layoutMode === 'layered'}
                  onClick={() => setLayoutMode('layered')}
                >
                  Layer groups
                </button>
                <button
                  aria-pressed={layoutMode === 'hierarchy'}
                  onClick={() => setLayoutMode('hierarchy')}
                >
                  Call hierarchy
                </button>
              </div>
              <button
                className="secondary icon-button"
                onClick={() => setLarge(!large)}
              >
                {large ? <Minimize2 size={16} /> : <Maximize2 size={16} />}{' '}
                {large ? 'Compact' : 'Expand'}
              </button>
            </div>
          </div>

          <div className="arch-filter-row">
            <button
              className="arch-chip"
              aria-pressed={activeLayers.size === system.layers.length}
              onClick={() =>
                setActiveLayers(new Set(system.layers.map((l) => l.id)))
              }
            >
              All layers
            </button>
            {system.layers.map((l) => {
              const count = system.nodes.filter((n) => n.layer === l.id).length;
              return (
                <button
                  key={l.id}
                  className="arch-chip"
                  aria-pressed={activeLayers.has(l.id)}
                  onClick={() => toggleLayer(l.id)}
                >
                  {l.label} <span className="arch-chip-count">{count}</span>
                </button>
              );
            })}
            {disconnected.length > 0 && (
              <button
                className="arch-chip"
                aria-pressed={hideIsolated}
                onClick={() => setHideIsolated((v) => !v)}
              >
                Hide isolated ({disconnected.length})
              </button>
            )}
            <div className="arch-export-menu" style={{ marginLeft: 'auto' }}>
              <button className="secondary icon-button" onClick={exportJson}>
                <Download size={14} /> JSON
              </button>
              <button className="secondary icon-button" onClick={exportSvg}>
                <Download size={14} /> SVG
              </button>
              <button className="secondary icon-button" onClick={exportPng}>
                <Download size={14} /> PNG
              </button>
              {exportStatus && <small className="muted">{exportStatus}</small>}
            </div>
          </div>

          <div className="repo-fields">
            <label>
              Search component, file, symbol or route
              <input
                value={componentQuery}
                onChange={(e) => setComponentQuery(e.target.value)}
                placeholder="Filter diagram components…"
              />
            </label>
            <label>
              Relationship filter
              <select
                aria-label="Relationship filter"
                value={kindFilter}
                onChange={(e) => setKindFilter(e.target.value)}
              >
                <option value="all">All relationship kinds</option>
                {edgeKinds.map((k) => (
                  <option key={k} value={k}>
                    {k}
                  </option>
                ))}
                {cycles.length > 0 && (
                  <option value="cycles">Circular dependency edges only</option>
                )}
              </select>
            </label>
            <label>
              Inspect component
              <select
                aria-label="Inspect component"
                value={pick.node || ''}
                onChange={(e) =>
                  setPick(e.target.value ? { node: e.target.value } : {})
                }
              >
                <option value="">Choose component</option>
                {system.nodes
                  .filter(
                    (n) =>
                      !componentQuery ||
                      [n.label, n.layer, ...n.files, ...(n.symbols || [])]
                        .join(' ')
                        .toLowerCase()
                        .includes(componentQuery.toLowerCase()) ||
                      n.id === pick.node
                  )
                  .map((n) => (
                    <option key={n.id} value={n.id}>
                      {n.label}
                    </option>
                  ))}
              </select>
            </label>
          </div>

          {system.nodes.length ? (
            <FlowCanvas
              key={graphMode + '-' + layoutMode + '-' + String(large)}
              system={system}
              graphMode={graphMode}
              layoutMode={layoutMode}
              activeLayers={activeLayers}
              kindFilter={kindFilter}
              searchQuery={componentQuery}
              hideIsolated={hideIsolated}
              large={large}
              onPick={setPick}
              selected={pick.node || ''}
              onLayoutSnapshot={handleLayoutSnapshot}
            />
          ) : (
            <p className="note">
              No application relationships were recognized within the indexed
              scope.
            </p>
          )}

          <div className="arch-journeys">
            <div className="pf-inline">
              <div>
                <h3>Request journeys</h3>
                <small>
                  Observed client request, matching endpoint and service calls
                  in its handler. Calls are static candidates, not a recorded
                  execution order.
                </small>
              </div>
            </div>
            {system.requests.slice(0, 8).map((r, i) => (
              <details className="arch-journey" key={i}>
                <summary>
                  <span className="pf-tag neutral">{r.method}</span>
                  <strong>{r.path}</strong>
                  <span className="muted">
                    {r.handler || 'Matched handler'}
                  </span>
                </summary>
                <div className="journey-chain">
                  <div>
                    <Monitor size={18} />
                    <b>Frontend request</b>
                    <Source
                      repo={repo}
                      sha={sha}
                      file={r.file}
                      line={r.line}
                    />
                  </div>
                  <ArrowRight size={20} />
                  <div>
                    <Server size={18} />
                    <b>{r.handler || 'API handler'}</b>
                    <Source
                      repo={repo}
                      sha={sha}
                      file={r.target_file}
                      line={r.target_line}
                    />
                  </div>
                  <ArrowRight size={20} />
                  <div>
                    <Workflow size={18} />
                    <b>Imported service calls</b>
                    {r.handler_calls?.length ? (
                      r.handler_calls.map((c, j) => (
                        <div key={j} className="journey-call">
                          <code>{c.symbol}</code>
                          <Source
                            repo={repo}
                            sha={sha}
                            file={r.target_file}
                            line={c.line}
                          />
                          <Source
                            repo={repo}
                            sha={sha}
                            file={c.target_file}
                          />
                        </div>
                      ))
                    ) : (
                      <small>No direct imported calls recognized.</small>
                    )}
                  </div>
                </div>
              </details>
            ))}
            {!system.requests.length && (
              <p className="muted">
                No uniquely matched frontend request was found; inspect declared
                routes and source evidence instead.
              </p>
            )}
            {system.requests.length > 8 && (
              <small>
                Showing 8 requests. More are available in API contracts.
              </small>
            )}
          </div>

          <div className="arch-legend">
            {Object.entries(edgeColor).map(([k, c]) => (
              <span key={k}>
                <i style={{ background: c }} />
                {k}
              </span>
            ))}
            <span>
              <i style={{ background: '#d97706' }} />
              circular dependency
            </span>
          </div>

          <div className="arch-inspector">
            <div>
              <h3>
                {node
                  ? node.label
                  : pick.relations?.length
                  ? 'Selected connection'
                  : 'Inspect a component'}
              </h3>
              <p className="muted">
                {node
                  ? node.evidence_kind
                  : 'Choose any component or relationship to see its exact source evidence.'}
              </p>
              {node && node.symbols && node.symbols.length > 0 && (
                <div className="arch-symbols">
                  {node.symbols.slice(0, 12).map((s) => (
                    <code key={s}>{s}</code>
                  ))}
                </div>
              )}
              {node &&
                node.files.map((p) => (
                  <Source key={p} repo={repo} sha={sha} file={p} />
                ))}
              {node &&
                node.routes.slice(0, 12).map((r, i) => (
                  <div className="arch-route-mini" key={i}>
                    <span className="pf-tag neutral">{r.method}</span>
                    <code>{r.path}</code>
                    <Source
                      repo={repo}
                      sha={sha}
                      file={r.file}
                      line={r.line}
                    />
                  </div>
                ))}
              {node &&
                node.unknown_dependencies &&
                node.unknown_dependencies.length > 0 && (
                  <div style={{ marginTop: 10 }}>
                    <strong>Unresolved (unknown) imports</strong>
                    {node.unknown_dependencies.map((u, idx) => (
                      <div className="arch-route-mini" key={idx}>
                        <span className="arch-badge unknown">{u.status}</span>
                        <code>{u.target}</code>
                        <Source
                          repo={repo}
                          sha={sha}
                          file={u.file}
                          line={u.line}
                        />
                      </div>
                    ))}
                  </div>
                )}
              {nodeCycles.length > 0 && (
                <div style={{ marginTop: 10 }}>
                  <strong>Participates in circular dependencies</strong>
                  {nodeCycles.map((c, idx) => (
                    <div className="arch-cycle-chain" key={idx}>
                      {c.labels.join(' → ')} → {c.labels[0]}
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div>
              <h3>
                Relationship evidence{' '}
                {related.length > 0 ? '(' + related.length + ')' : ''}
              </h3>
              {related.slice(0, 24).map((e, i) => (
                <details
                  className="arch-evidence"
                  key={i}
                  open={pick.relations !== undefined}
                >
                  <summary>
                    <span>
                      {name(e.source)} <ArrowRight size={12} />{' '}
                      {name(e.target)}
                    </span>
                    <small>
                      {e.kind} · {e.basis || 'direct'} · {e.count}
                    </small>
                  </summary>
                  {e.evidence.map((v, j) => (
                    <div key={j}>
                      <p>{v.description}</p>
                      <Source
                        repo={repo}
                        sha={sha}
                        file={v.file}
                        line={v.line}
                      />
                    </div>
                  ))}
                </details>
              ))}
              {!related.length && (
                <p className="muted">No selected relationships.</p>
              )}
            </div>
          </div>
        </Tabs.Content>

        <Tabs.Content value="routes" className="ui-tabcontent">
          <div className="arch-search">
            <Search size={17} />
            <input
              aria-label="Search API contracts"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search route, method or file…"
            />
          </div>
          <h3>Frontend → backend matches ({matched.length})</h3>
          <div className="table-wrap">
            <table className="lab-table arch-table">
              <thead>
                <tr>
                  <th>Request</th>
                  <th>Frontend evidence</th>
                  <th>Backend handler</th>
                </tr>
              </thead>
              <tbody>
                {matched.map((r, i) => (
                  <tr key={i}>
                    <td>
                      <span className="pf-tag neutral">{r.method}</span>{' '}
                      <code>{r.path}</code>
                    </td>
                    <td>
                      <Source
                        repo={repo}
                        sha={sha}
                        file={r.file}
                        line={r.line}
                      />
                    </td>
                    <td>
                      <Source
                        repo={repo}
                        sha={sha}
                        file={r.target_file}
                        line={r.target_line}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!matched.length && (
            <p className="muted">No matching literal requests in this selection.</p>
          )}
          <h3>Detected backend routes ({filtered.length})</h3>
          <div className="table-wrap">
            <table className="lab-table arch-table">
              <thead>
                <tr>
                  <th>Method / route</th>
                  <th>Handler</th>
                  <th>Registration evidence</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((r, i) => (
                  <tr key={i}>
                    <td>
                      <span className="pf-tag neutral">{r.method}</span>{' '}
                      <code>{r.path}</code>
                    </td>
                    <td>
                      <code>{r.handler}</code>
                      <Source
                        repo={repo}
                        sha={sha}
                        file={r.file}
                        line={r.line}
                      />
                    </td>
                    <td>
                      {r.registered_by ? (
                        <Source
                          repo={repo}
                          sha={sha}
                          file={r.registered_by}
                          line={r.registration_line}
                        />
                      ) : (
                        <span className="muted">
                          Direct declaration / no registration found
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {system.unmatched_requests.length > 0 && (
            <p className="note">
              {system.unmatched_requests.length} literal requests had no unique
              matching route. They are not drawn as verified HTTP connections.
            </p>
          )}
        </Tabs.Content>

        <Tabs.Content value="diagnostics" className="ui-tabcontent">
          <div className="arch-diag-grid">
            <div className="arch-diag-card">
              <h3>
                <RefreshCw size={16} /> Circular dependencies ({cycles.length})
              </h3>
              {cycles.length ? (
                cycles.map((c, i) => (
                  <details className="arch-evidence" key={i} open={i < 3}>
                    <summary>
                      <span>
                        {c.labels.join(' → ')} → {c.labels[0]}
                      </span>
                      <small>
                        {c.kind} · {c.length} nodes
                      </small>
                    </summary>
                    {c.evidence.map((ev, j) => (
                      <div key={j}>
                        <p>{c.kind === 'file' ? 'Imports ' : ''}{ev.target}</p>
                        <Source
                          repo={repo}
                          sha={sha}
                          file={ev.file}
                          line={ev.line}
                        />
                      </div>
                    ))}
                  </details>
                ))
              ) : (
                <p className="muted">
                  No representative short cycles detected in the bounded static graph.
                </p>
              )}
            </div>

            <div className="arch-diag-card">
              <h3>
                <HelpCircle size={16} /> Unresolved dependencies (
                {unresolved.length})
              </h3>
              {unresolved.length ? (
                unresolved.map((u, i) => (
                  <div className="arch-evidence" key={i}>
                    <div
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        gap: 8,
                        alignItems: 'center',
                      }}
                    >
                      <code>{u.target}</code>
                      <span className="arch-badge unknown">{u.status}</span>
                    </div>
                    <p>{u.reason}</p>
                    <Source
                      repo={repo}
                      sha={sha}
                      file={u.file}
                      line={u.line}
                    />
                  </div>
                ))
              ) : (
                <p className="muted">
                  No unresolved local references detected within the analyzed scope.
                </p>
              )}
            </div>

            <div className="arch-diag-card">
              <h3>
                <Unlink size={16} /> Potentially disconnected components (
                {disconnected.length})
              </h3>
              {disconnected.length ? (
                disconnected.map((d, i) => (
                  <div className="arch-evidence" key={i}>
                    <strong>{d.label}</strong>{' '}
                    <small className="muted">({d.layer})</small>
                    <p>{d.reason}</p>
                    {d.files.map((f) => (
                      <Source key={f} repo={repo} sha={sha} file={f} />
                    ))}
                  </div>
                ))
              ) : (
                <p className="muted">
                  No isolated application components detected within the analyzed scope.
                </p>
              )}
            </div>

            <div className="arch-diag-card">
              <h3>
                <Info size={16} /> Analysis coverage & engines
              </h3>
              <p className="muted">
                Python parser:{' '}
                <code>{system.analysis?.parsers?.python || 'ast'}</code> · JS/TS
                parser:{' '}
                <code>{system.analysis?.parsers?.js_ts || 'not recorded'}</code>{' '}
                · Graph engine:{' '}
                <code>{system.analysis?.graph_engine || 'not recorded'}</code>
              </p>
              <p className="muted">
                Indexed file nodes:{' '}
                <strong>{system.analysis?.file_nodes ?? '—'}</strong> · File
                dependency edges:{' '}
                <strong>{system.analysis?.file_edges ?? '—'}</strong>
              </p>
              <p className="muted">
                Unresolved imports are explicitly labeled <code>unknown</code>{' '}
                rather than fabricated as synthetic modules or services.
              </p>
            </div>
            {system.architecture_changes && (
              <div className="arch-diag-card">
                <h3>
                  <Layers3 size={16} /> Window architecture delta
                </h3>
                <p className="muted">
                  Added components:{' '}
                  <strong>
                    {system.architecture_changes.added_components.length}
                  </strong>{' '}
                  · Removed:{' '}
                  <strong>
                    {system.architecture_changes.coverage_complete
                      ? system.architecture_changes.removed_components.length
                      : 'Unknown'}
                  </strong>{' '}
                  · Added relationships:{' '}
                  <strong>
                    {system.architecture_changes.added_relationships}
                  </strong>{' '}
                  · Removed:{' '}
                  <strong>
                    {system.architecture_changes.removed_relationships ??
                      'Unknown'}
                  </strong>
                </p>
                {system.architecture_changes.added_components.length > 0 && (
                  <p className="muted">
                    + Components:{' '}
                    {system.architecture_changes.added_components
                      .slice(0, 8)
                      .join(', ')}
                  </p>
                )}
                {system.architecture_changes.added_integrations &&
                  system.architecture_changes.added_integrations.length > 0 && (
                    <p className="muted">
                      + Integrations:{' '}
                      {system.architecture_changes.added_integrations.join(', ')}
                    </p>
                  )}
                {system.architecture_changes.added_cycles &&
                  system.architecture_changes.added_cycles.length > 0 && (
                    <p className="muted">
                      + New cycles:{' '}
                      {system.architecture_changes.added_cycles.length}
                    </p>
                  )}
                <small className="muted">
                  {system.architecture_changes.scope}
                </small>
              </div>
            )}
          </div>
        </Tabs.Content>

        <Tabs.Content value="evidence" className="ui-tabcontent">
          <h3>Component inventory</h3>
          <div className="arch-inventory">
            {system.nodes.map((n) => {
              const p = palette[n.layer] || palette.service;
              const Icon = p.icon;
              return (
                <details key={n.id} className="arch-evidence">
                  <summary>
                    <span>
                      <Icon size={18} color={p.fg} />
                      {n.label}
                    </span>
                    <small>{n.detail}</small>
                  </summary>
                  <p>
                    {n.evidence_kind}
                    {n.basis ? ` (${n.basis})` : ''}
                  </p>
                  {n.files.map((f) => (
                    <Source key={f} repo={repo} sha={sha} file={f} />
                  ))}
                  {n.file_count > n.files.length && (
                    <small>
                      Additional files grouped under this component.
                    </small>
                  )}
                  {system.edges
                    .filter(
                      (e) => e.target === n.id && e.kind === 'uses client'
                    )
                    .flatMap((e) => e.evidence)
                    .map((v, i) => (
                      <Source
                        key={i}
                        repo={repo}
                        sha={sha}
                        file={v.file}
                        line={v.line}
                      />
                    ))}
                </details>
              );
            })}
          </div>
        </Tabs.Content>
      </Tabs.Root>

      <p className="note arch-disclaimer">
        {system.method}{' '}
        {system.extra_html_files > 0
          ? system.extra_html_files +
            ' HTML files were inspected only for architecture. '
          : ''}
        {system.edge_count > system.edges.length
          ? 'The diagram shows a bounded subset of relationships. '
          : ''}
        Client-library imports, URL hints, and static-mount associations do not
        confirm deployed services or runtime network traffic.
      </p>
    </section>
  );
}
