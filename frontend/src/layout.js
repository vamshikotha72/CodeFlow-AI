// Left-to-right layout: one column per layer (depth from the entry file), files sorted by folder inside a column.
export const COL_W = 300;
export const ROW_H = 84;

const PALETTE = ["#0b6e76", "#7a4e9e", "#a8532d", "#3d7a3f", "#2d5fa8", "#8a6d1d", "#a33a6a", "#4f5d75"];

export function groupColor(group) {
  let h = 0;
  for (const ch of group) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return PALETTE[h % PALETTE.length];
}

export function layoutNodes(nodes) {
  const columns = {};
  for (const n of nodes) (columns[n.layer] ||= []).push(n);
  const pos = {};
  for (const [layer, list] of Object.entries(columns)) {
    list.sort((a, b) => a.group.localeCompare(b.group) || a.path.localeCompare(b.path));
    const offset = (Math.max(...Object.values(columns).map((c) => c.length)) - list.length) * (ROW_H / 2);
    list.forEach((n, i) => (pos[n.id] = { x: Number(layer) * COL_W, y: offset + i * ROW_H }));
  }
  return pos;
}
