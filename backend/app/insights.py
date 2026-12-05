"""Turns static analysis into text outputs using Gemini (required)."""
from pathlib import Path

from . import llm
from .graph import build_adj, find_cycles

SYSTEM = (
    "You are a senior engineer onboarding a new teammate to an unfamiliar codebase. "
    "Be accurate and concrete. Only state what the provided code and file list support; if something is unclear, say so. "
    "Write in plain, friendly English for someone who just joined. Use Markdown."
)


def _read(root: Path, path: str, max_chars: int) -> str:
    try:
        return (root / path).read_text(encoding="utf-8", errors="ignore")[:max_chars]
    except OSError:
        return ""


def digest(analysis: dict, root: Path, budget: int = 24000) -> str:
    files = analysis["files"]
    adj, radj = build_adj(files)
    lines = [f"Repository: {analysis['name']}", f"Detected stack: {', '.join(analysis['stack']) or 'unknown'}",
             f"Entry points: {', '.join(analysis['entries']) or 'none detected'}", "", "Files (path | language | lines | role):"]
    for f in files[:250]:
        lines.append(f"- {f['path']} | {f['language']} | {f['lines']} | {f['role']}")
    edges = [(a, b) for a in adj for b in adj[a]][:120]
    if edges:
        lines += ["", "Imports between files (importer -> imported):"] + [f"- {a} -> {b}" for a, b in edges]
    if analysis["readme"]:
        lines += ["", "README excerpt:", analysis["readme"][:1500]]
    key = list(dict.fromkeys(analysis["entries"] + sorted(adj, key=lambda p: -len(radj[p]))))[:8]
    lines.append("")
    text = "\n".join(lines)
    for path in key:
        chunk = _read(root, path, 2200)
        if len(text) + len(chunk) > budget:
            break
        text += f"\n--- {path} (first lines) ---\n{chunk}\n"
    return text[:budget]


def _top_folders(analysis: dict) -> list[tuple[str, int, int]]:
    agg: dict[str, list[int]] = {}
    for f in analysis["files"]:
        if f["kind"] == "code":
            row = agg.setdefault(f["group"], [0, 0])
            row[0] += 1
            row[1] += f["lines"]
    return sorted(((g, c, l) for g, (c, l) in agg.items()), key=lambda r: -r[2])


# ---------------- 6. project summary ----------------

async def summary(analysis: dict, root: Path) -> tuple[str, bool]:
    prompt = (
        digest(analysis, root)
        + "\n\nWrite a project summary with these sections: **What it does** (2-3 sentences), **Tech stack**, "
        "**How it is organised** (the main folders and what lives in each), **How to run it** (only if the code/README shows how; else say so), "
        "and **Where to start reading** (3 files, in order, with one line each). Keep it under 350 words."
    )
    text = await llm.generate(prompt, SYSTEM)
    return text, True


# ---------------- 1. architecture description ----------------

async def architecture_text(analysis: dict, root: Path) -> tuple[str, bool]:
    prompt = (
        digest(analysis, root)
        + "\n\nDescribe the architecture: the main layers/components, how they talk to each other, and where data comes in and goes out. "
        "Use a short bullet list (one bullet per component, naming the real files) followed by one short paragraph on the overall flow. Under 250 words."
    )
    text = await llm.generate(prompt, SYSTEM)
    return text, True


# ---------------- 2. code explanation ----------------

async def explanation(analysis: dict, root: Path) -> tuple[str, bool]:
    prompt = (
        digest(analysis, root, budget=28000)
        + "\n\nExplain this codebase to a new teammate in clear text. Structure: (1) the big picture in a short paragraph, "
        "(2) a walkthrough of what happens when the app starts and handles its main use case, naming the real files and functions in order, "
        "(3) the key concepts or data structures they must understand, (4) three things that are easy to get wrong. "
        "Use headings and short paragraphs. Under 600 words."
    )
    text = await llm.generate(prompt, SYSTEM, max_tokens=3000)
    return text, True


# ---------------- 3. per-file briefs ----------------

async def file_briefs(analysis: dict, root: Path) -> tuple[dict[str, str], bool]:
    briefs = {f["path"]: f["brief"] for f in analysis["files"]}
    adj, radj = build_adj(analysis["files"])
    code = [f for f in analysis["files"] if f["kind"] == "code"]
    code.sort(key=lambda f: (not f["entry"], -len(radj.get(f["path"], [])), f["path"]))
    targets = code[:60]
    for i in range(0, len(targets), 12):
        chunk = targets[i : i + 12]
        blocks = []
        for f in chunk:
            head = _read(root, f["path"], 1100)
            names = ", ".join(fn["name"] for fn in f["funcs"][:12])
            blocks.append(f"### {f['path']}\nimports from repo: {', '.join(f['deps'][:6]) or 'none'}\nfunctions: {names or 'none'}\n```\n{head}\n```")
        prompt = (
            "For each file below, write ONE sentence (max 22 words) saying what the file does. "
            "Return JSON only: an object mapping each exact file path to its sentence.\n\n" + "\n\n".join(blocks)
        )
        data = llm.parse_json(await llm.generate(prompt, SYSTEM, as_json=True, max_tokens=2048))
        if not isinstance(data, dict):
            raise RuntimeError("Gemini did not return valid JSON for file briefs")
        for path, text in data.items():
            if path in briefs and isinstance(text, str) and text.strip():
                briefs[path] = text.strip()
    return briefs, True


# ---------------- 5. bug explanation ----------------

async def explain_bug(error_text: str, frames: list[dict], root: Path, files: dict, mode: str) -> dict:
    blocks = []
    for fr in frames[-3:]:
        sn = _read_snippet(root, fr["path"], fr.get("line"))
        blocks.append(f"### {fr['path']} (line {fr.get('line') or '?'}, function {fr.get('func') or '?'})\n```\n{sn}\n```")
    kind = "stack trace" if mode == "trace" else "bug description (no stack trace was given; the files below are guesses ranked by keyword match)"
    prompt = (
        f"A developer reports this {kind}:\n\n{error_text[:3000]}\n\nRelevant code:\n\n" + "\n\n".join(blocks) +
        '\n\nReturn JSON only with keys: "culprit_file" (one of the file paths above), "culprit_line" (integer or null), '
        '"what_went_wrong" (2-3 sentences, plain English), "how_to_fix" (concrete steps; include a short code change if clear). '
        "If you cannot tell, say so in what_went_wrong rather than guessing."
    )
    data = llm.parse_json(await llm.generate(prompt, SYSTEM, as_json=True, max_tokens=1500))
    if not isinstance(data, dict):
        raise RuntimeError("Gemini did not return valid JSON for bug explanation")
    return data


def _read_snippet(root: Path, path: str, line: int | None) -> str:
    try:
        lines = (root / path).read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return ""
    if line:
        lo, hi = max(0, line - 15), min(len(lines), line + 10)
    else:
        lo, hi = 0, min(len(lines), 40)
    return "\n".join(f"{i + 1}: {l}" for i, l in enumerate(lines[lo:hi], start=lo))
