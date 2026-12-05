"""Bug locator: parse stack traces into repo files, or rank suspect files by keyword when there is no trace."""
import re
from pathlib import Path

PY_FRAME = re.compile(r'File "([^"]+)", line (\d+)(?:, in ([^\s]+))?')
JS_FRAME = re.compile(r"at\s+(?:async\s+)?(?:([^\s(]+)\s+)?\(?([^\s()]+\.(?:jsx?|tsx?|mjs|cjs|vue)):(\d+)(?::\d+)?\)?")
JVM_FRAME = re.compile(r"at\s+[\w.$<>]+\(([\w$]+\.(?:java|kt|scala)):(\d+)\)")
GO_FRAME = re.compile(r"([\w./-]+\.go):(\d+)")
STOP = {"the", "and", "for", "with", "that", "this", "when", "not", "error", "exception", "line", "file", "from",
        "none", "true", "false", "traceback", "recent", "call", "last", "most", "def", "return", "import", "does", "doesn"}


def match_file(frame_path: str, by_base: dict[str, list[str]]) -> str | None:
    fp = frame_path.replace("\\", "/")
    cands = by_base.get(fp.rsplit("/", 1)[-1], [])
    best, best_score = None, 0
    fparts = fp.split("/")[::-1]
    for cand in cands:
        score = 0
        for a, b in zip(fparts, cand.split("/")[::-1]):
            if a != b:
                break
            score += 1
        if score > best_score:
            best, best_score = cand, score
    return best


def parse_trace(text: str, by_base: dict[str, list[str]]) -> list[dict]:
    """Return frames in call order (outermost first, the failing call last), limited to files in the repo."""
    py = [(m.group(1), int(m.group(2)), m.group(3)) for m in PY_FRAME.finditer(text)]
    if py:
        raw = py  # Python prints the oldest call first
    else:
        js = [(m.group(2), int(m.group(3)), m.group(1)) for m in JS_FRAME.finditer(text)]
        jvm = [(m.group(1), int(m.group(2)), None) for m in JVM_FRAME.finditer(text)]
        go = [(m.group(1), int(m.group(2)), None) for m in GO_FRAME.finditer(text)]
        raw = list(reversed(js or jvm or go))  # these print the most recent call first
    frames = []
    for fpath, line, func in raw:
        target = match_file(fpath, by_base)
        if not target:
            continue
        if frames and frames[-1]["path"] == target:
            frames[-1].update(line=line, func=func or frames[-1]["func"])
        else:
            frames.append({"path": target, "line": line, "func": func})
    return frames


def error_line(text: str) -> str:
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    for l in reversed(lines):
        if re.search(r"\b\w*(Error|Exception|Panic|panic)\b", l):
            return l[:300]
    return lines[-1][:300] if lines else ""


def _tokens(text: str) -> set[str]:
    out = set()
    for word in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", text):
        for part in re.split(r"_|(?<=[a-z])(?=[A-Z])", word):
            part = part.lower()
            if len(part) > 2 and part not in STOP:
                out.add(part)
    return out


def suspects(text: str, files: list[dict], root: Path, k: int = 5) -> list[str]:
    """No stack trace: score each code file by how many words from the description appear in its path,
    function names and body (a tiny inverted-index style ranking)."""
    words = _tokens(text)
    scores = []
    for f in files:
        if f["kind"] != "code":
            continue
        score = 0.0
        path_tokens = _tokens(f["path"])
        score += 3 * len(words & path_tokens)
        score += 2 * len(words & _tokens(" ".join(fn["name"] for fn in f["funcs"])))
        try:
            body = (root / f["path"]).read_text(encoding="utf-8", errors="ignore").lower()
        except OSError:
            body = ""
        for w in words:
            score += min(body.count(w), 5) * 0.4
        if score > 0:
            scores.append((score, f["path"]))
    scores.sort(key=lambda s: (-s[0], s[1]))
    return [p for _, p in scores[:k]]


def snippet(root: Path, path: str, line: int | None, radius: int = 12) -> dict:
    try:
        lines = (root / path).read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return {"path": path, "start": 1, "text": "", "highlight": line}
    if line:
        start = max(1, line - radius)
        end = min(len(lines), line + radius)
    else:
        start, end = 1, min(len(lines), 2 * radius)
    return {"path": path, "start": start, "text": "\n".join(lines[start - 1 : end]), "highlight": line}
