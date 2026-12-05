"""Graph algorithms over the file dependency graph (BFS, Tarjan SCC, degree ranking)."""
from collections import deque


def build_adj(files: list[dict]) -> tuple[dict, dict]:
    """adj[a] = files that a imports; radj[b] = files that import b. Code files only."""
    code = {f["path"] for f in files if f["kind"] == "code"}
    adj = {p: [] for p in code}
    radj = {p: [] for p in code}
    for f in files:
        if f["kind"] != "code":
            continue
        for dep in f["deps"]:
            if dep in code and dep != f["path"]:
                adj[f["path"]].append(dep)
                radj[dep].append(f["path"])
    return adj, radj


def bfs_layers(adj: dict, starts: list[str]) -> dict[str, int]:
    """Breadth-first depth from the entry points: depth 0 = entry file, 1 = what it imports, ..."""
    depth = {s: 0 for s in starts if s in adj}
    queue = deque(depth)
    while queue:
        cur = queue.popleft()
        for nxt in adj[cur]:
            if nxt not in depth:
                depth[nxt] = depth[cur] + 1
                queue.append(nxt)
    return depth


def bfs_steps(adj: dict, starts: list[str], limit: int = 60) -> list[dict]:
    """Visit order for the code-flow animation. Each step records which file led to it."""
    steps, seen = [], set()
    queue = deque()
    for s in starts:
        if s in adj and s not in seen:
            seen.add(s)
            steps.append({"node": s, "from": None, "depth": 0})
            queue.append((s, 0))
    while queue and len(steps) < limit:
        cur, d = queue.popleft()
        for nxt in adj[cur]:
            if nxt not in seen and len(steps) < limit:
                seen.add(nxt)
                steps.append({"node": nxt, "from": cur, "depth": d + 1})
                queue.append((nxt, d + 1))
    return steps


def find_cycles(adj: dict) -> list[list[str]]:
    """Circular imports = strongly connected components with more than one file (iterative Tarjan)."""
    index, counter = {}, 0
    low, on_stack, stack, result = {}, set(), [], []
    for root in adj:
        if root in index:
            continue
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on_stack.add(root)
        work = [(root, iter(adj.get(root, [])))]
        while work:
            v, it = work[-1]
            advanced = False
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter
                    counter += 1
                    stack.append(w)
                    on_stack.add(w)
                    work.append((w, iter(adj.get(w, []))))
                    advanced = True
                    break
                if w in on_stack:
                    low[v] = min(low[v], index[w])
            if advanced:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[v])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    on_stack.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                if len(comp) > 1:
                    result.append(sorted(comp))
    return result


def blast_radius(radj: dict, start: str, max_depth: int = 2, limit: int = 8) -> list[str]:
    """Files that (transitively) import `start` — what else could break if it is buggy."""
    seen, out = {start}, []
    queue = deque([(start, 0)])
    while queue and len(out) < limit:
        cur, d = queue.popleft()
        if d == max_depth:
            continue
        for nxt in radj.get(cur, []):
            if nxt not in seen:
                seen.add(nxt)
                out.append(nxt)
                queue.append((nxt, d + 1))
    return out[:limit]


def pick_nodes(adj: dict, radj: dict, entries: list[str], limit: int = 70) -> list[str]:
    """Keep the most connected files so large repos stay readable."""
    degree = {p: len(adj[p]) + len(radj[p]) for p in adj}
    connected = [p for p in adj if degree[p] > 0 or p in entries]
    connected.sort(key=lambda p: (p not in entries, -degree[p], p))
    return connected[:limit]


def induced_edges(adj: dict, nodes: set[str]) -> list[dict]:
    return [{"source": a, "target": b} for a in nodes for b in adj.get(a, []) if b in nodes]
