import { useMemo } from "react";
import ReactFlow, { Background, Controls, MarkerType } from "reactflow";
import { groupColor, layoutNodes } from "../layout.js";

const AMBER = "#f2a900";
const RED = "#c8372d";

function label(n, tone) {
  return (
    <div className="gnode">
      <strong>{n.label}</strong>
      <span>{n.path.includes("/") ? n.path.slice(0, n.path.lastIndexOf("/")) : "root"}</span>
      {tone === "culprit" && <em className="tag tag-bug">bug is here</em>}
      {tone === "impacted" && <em className="tag tag-warn">may be affected</em>}
    </div>
  );
}

/**
 * Shared graph renderer.
 * `steps` + `current` turn it into an animation: visited files light up, the current one glows,
 * and the edge that led to it animates. Without `steps` it is a static architecture map.
 */
export default function Graph({ nodes, edges, steps = null, current = -1, bug = false }) {
  const pos = useMemo(() => layoutNodes(nodes), [nodes]);
  const stepIndex = useMemo(() => {
    const m = new Map();
    (steps || []).forEach((s, i) => m.set(s.node, i));
    return m;
  }, [steps]);
  const stepEdges = useMemo(() => {
    const m = new Map();
    (steps || []).forEach((s, i) => s.from && m.set(`${s.from}->${s.node}`, i));
    return m;
  }, [steps]);

  const rfNodes = nodes.map((n) => {
    const idx = stepIndex.get(n.id);
    const animated = steps !== null;
    const visited = idx !== undefined && idx <= current;
    const isCurrent = idx === current;
    const isCulprit = bug && n.kind === "culprit";
    const color = groupColor(n.group);
    let background = "#fff";
    let borderColor = color;
    let opacity = 1;
    let boxShadow = "none";
    let tone = isCulprit && visited ? "culprit" : n.kind === "impacted" && current >= (steps?.length || 0) - 1 ? "impacted" : "";
    if (animated) {
      opacity = visited ? 1 : n.kind === "impacted" ? 0.25 : 0.3;
      if (isCurrent) {
        background = isCulprit ? "#fde8e6" : "#fff4d6";
        borderColor = isCulprit ? RED : AMBER;
        boxShadow = `0 0 0 4px ${isCulprit ? "rgba(200,55,45,.25)" : "rgba(242,169,0,.3)"}`;
      }
      if (tone === "impacted") opacity = 0.85;
    }
    return {
      id: n.id,
      position: pos[n.id],
      data: { label: label(n, tone) },
      draggable: true,
      style: { width: 220, borderRadius: 6, border: `2px solid ${borderColor}`, background, opacity, boxShadow, transition: "all .35s ease", padding: 8 },
    };
  });

  const rfEdges = edges.map((e) => {
    const key = `${e.source}->${e.target}`;
    const idx = stepEdges.get(key);
    const onPath = idx !== undefined;
    const reached = onPath && idx <= current;
    const active = onPath && idx === current;
    const stroke = reached ? (bug ? RED : "#0b6e76") : "#b8c2cb";
    return {
      id: key,
      source: e.source,
      target: e.target,
      animated: active,
      markerEnd: { type: MarkerType.ArrowClosed, color: stroke },
      style: { stroke, strokeWidth: reached ? 2.5 : 1.2, opacity: steps && !reached && onPath ? 0.4 : steps && !onPath ? 0.35 : 1 },
    };
  });
  // bug mode: the call path can include hops that are not direct imports, so add them explicitly
  if (steps) {
    for (const [key, idx] of stepEdges) {
      if (rfEdges.some((e) => e.id === key)) continue;
      const [source, target] = key.split("->");
      const reached = idx <= current;
      const stroke = reached ? (bug ? RED : "#0b6e76") : "#b8c2cb";
      rfEdges.push({ id: key, source, target, animated: idx === current, markerEnd: { type: MarkerType.ArrowClosed, color: stroke }, style: { stroke, strokeWidth: reached ? 2.5 : 1.2, strokeDasharray: "6 4", opacity: reached ? 1 : 0.4 } });
    }
  }

  return (
    <div className="graph">
      <ReactFlow nodes={rfNodes} edges={rfEdges} fitView fitViewOptions={{ padding: 0.15 }} minZoom={0.1} nodesConnectable={false} proOptions={{ hideAttribution: true }}>
        <Background color="#d9e0e6" gap={22} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
