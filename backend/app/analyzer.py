"""Static analysis: parse every source file, extract structure, and resolve imports to repo files."""
import ast
import json
import posixpath
import re
import sys
from pathlib import Path

from .config import SKIP_DIRS

LANG = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "React (JSX)", ".ts": "TypeScript",
    ".tsx": "React (TSX)", ".mjs": "JavaScript", ".cjs": "JavaScript", ".vue": "Vue",
    ".java": "Java", ".kt": "Kotlin", ".go": "Go", ".rs": "Rust", ".c": "C", ".cpp": "C++",
    ".h": "C/C++ header", ".cs": "C#", ".rb": "Ruby", ".php": "PHP", ".swift": "Swift",
    ".html": "HTML", ".css": "CSS", ".scss": "SCSS", ".sql": "SQL", ".sh": "Shell",
}
OTHER_EXT = {".md", ".json", ".yml", ".yaml", ".toml", ".txt", ".ini", ".cfg", ".example"}
OTHER_NAMES = {"Dockerfile", "Makefile", "Procfile"}
SKIP_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Pipfile.lock"}
MAX_FILE_BYTES = 400_000
MAX_CODE_FILES = 1500
MAX_OTHER_FILES = 400

ENTRY_NAMES = {
    "main.py", "app.py", "manage.py", "__main__.py", "run.py", "server.py", "wsgi.py", "asgi.py",
    "index.js", "index.jsx", "index.ts", "index.tsx", "main.js", "main.jsx", "main.ts", "main.tsx",
    "server.js", "app.js",
}

ROLE_RULES = [
    (r"(^|/)(tests?|__tests__|spec)(/|$)|(^|/)test_|[._]test\.|[._]spec\.", "Tests"),
    (r"(^|/)(routes?|routers?|api|controllers?|views?|endpoints?|handlers?)(/|\.|_)", "API / routing"),
    (r"(^|/)(models?|schemas?|entities|types)(/|\.)", "Data models"),
    (r"(^|/)(db|database|repositor(y|ies)|dao|migrations?)(/|\.|_)", "Database access"),
    (r"(^|/)(config|settings|constants)(/|\.)", "Configuration"),
    (r"(^|/)(utils?|helpers?|lib|common|shared)(/|\.)", "Utilities"),
    (r"(^|/)(components?|ui|widgets?)(/|\.)|\.(jsx|tsx|vue)$", "UI components"),
    (r"(^|/)(pages?|screens?)(/|\.)", "UI pages"),
    (r"(^|/)(services?|core|logic|usecases?)(/|\.)", "Business logic"),
    (r"(^|/)(middleware|auth)(/|\.)", "Middleware / auth"),
]

KNOWN_LIBS = {
    "react": "React", "vue": "Vue", "next": "Next.js", "express": "Express", "fastapi": "FastAPI",
    "flask": "Flask", "django": "Django", "mongoose": "MongoDB (Mongoose)", "pymongo": "MongoDB",
    "motor": "MongoDB", "sqlalchemy": "SQLAlchemy", "tailwindcss": "Tailwind CSS", "vite": "Vite",
    "pytest": "pytest", "jest": "Jest", "typescript": "TypeScript", "redux": "Redux",
    "axios": "Axios", "reactflow": "React Flow", "numpy": "NumPy", "pandas": "pandas",
    "torch": "PyTorch", "tensorflow": "TensorFlow", "pydantic": "Pydantic", "celery": "Celery",
    "redis": "Redis", "prisma": "Prisma", "sequelize": "Sequelize", "socket.io": "Socket.IO",
    "angular": "Angular", "@angular/core": "Angular", "svelte": "Svelte", "scrapy": "Scrapy",
    "streamlit": "Streamlit", "opencv-python": "OpenCV", "cv2": "OpenCV", "sklearn": "scikit-learn",
}

JS_IMPORT = re.compile(
    r"""(?:import\s+(?:[\w*\s{},$]+?\s+from\s+)?|export\s+(?:\*|\{[^}]*\})\s+from\s+|require\(\s*|import\(\s*)['"]([^'"]+)['"]"""
)
JS_FUNC = re.compile(
    r"""(?:^|\n)\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s*\*?\s*(\w+)"""
    r"""|(?:^|\n)\s*(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*=>"""
)
JS_CLASS = re.compile(r"(?:^|\n)\s*(?:export\s+(?:default\s+)?)?class\s+(\w+)")
PY_FUNC = re.compile(r"^\s*(?:async\s+)?def\s+(\w+)", re.M)
PY_CLASS = re.compile(r"^\s*class\s+(\w+)", re.M)
PY_IMPORT_RE = re.compile(r"^\s*(?:from\s+([.\w]+)\s+import\s+([\w*, ()]+)|import\s+([\w., ]+))", re.M)


def read_text(path: Path) -> str | None:
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw[:2048]:
        return None
    return raw.decode("utf-8", errors="ignore")


def role_of(path: str) -> str:
    low = path.lower()
    for pattern, role in ROLE_RULES:
        if re.search(pattern, low):
            return role
    return "Core code"


def group_of(path: str) -> str:
    parts = path.split("/")
    if len(parts) == 1:
        return "(root)"
    if parts[0] in {"src", "app", "lib", "packages", "backend", "frontend", "server", "client", "apps"} and len(parts) > 2:
        return f"{parts[0]}/{parts[1]}"
    return parts[0]


def _end_lines(funcs: list[dict], total: int) -> None:
    funcs.sort(key=lambda f: f["line"])
    for i, fn in enumerate(funcs):
        fn.setdefault("end", (funcs[i + 1]["line"] - 1) if i + 1 < len(funcs) else total)


def parse_python(src: str) -> dict:
    info = {"imports": [], "funcs": [], "classes": [], "doc": "", "main_guard": False}
    total = src.count("\n") + 1
    try:
        tree = ast.parse(src)
    except (SyntaxError, ValueError):
        for m in PY_FUNC.finditer(src):
            info["funcs"].append({"name": m.group(1), "line": src.count("\n", 0, m.start()) + 1})
        info["classes"] = [m.group(1) for m in PY_CLASS.finditer(src)]
        for m in PY_IMPORT_RE.finditer(src):
            if m.group(1):
                info["imports"].append({"module": m.group(1).lstrip("."), "level": len(m.group(1)) - len(m.group(1).lstrip(".")), "names": [n.strip() for n in m.group(2).split(",")]})
            else:
                for mod in m.group(3).split(","):
                    info["imports"].append({"module": mod.strip().split(" as ")[0], "level": 0, "names": []})
        _end_lines(info["funcs"], total)
        return info

    info["doc"] = (ast.get_docstring(tree) or "").strip()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                info["imports"].append({"module": alias.name, "level": 0, "names": []})
        elif isinstance(node, ast.ImportFrom):
            info["imports"].append({"module": node.module or "", "level": node.level, "names": [a.name for a in node.names]})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            info["funcs"].append({"name": node.name, "line": node.lineno, "end": getattr(node, "end_lineno", node.lineno)})
        elif isinstance(node, ast.ClassDef):
            info["classes"].append(node.name)
    info["main_guard"] = bool(re.search(r"__name__\s*==\s*['\"]__main__['\"]", src))
    info["funcs"] = info["funcs"][:80]
    return info


def parse_js(src: str) -> dict:
    info = {"imports": [], "funcs": [], "classes": [], "doc": "", "main_guard": False}
    total = src.count("\n") + 1
    info["imports"] = [m.group(1) for m in JS_IMPORT.finditer(src)]
    for m in JS_FUNC.finditer(src):
        name = m.group(1) or m.group(2)
        info["funcs"].append({"name": name, "line": src.count("\n", 0, m.start(1 if m.group(1) else 2)) + 1})
    info["classes"] = [m.group(1) for m in JS_CLASS.finditer(src)]
    head = src.lstrip()[:600]
    block = re.match(r"/\*+\s*(.*?)\*/", head, re.S)
    if block:
        info["doc"] = re.sub(r"\s*\n\s*\*?\s*", " ", block.group(1)).strip()
    elif head.startswith("//"):
        info["doc"] = " ".join(line.lstrip("/ ").strip() for line in head.splitlines()[:2] if line.startswith("//"))
    info["funcs"] = info["funcs"][:80]
    _end_lines(info["funcs"], total)
    return info


def parse_generic(src: str) -> dict:
    return {"imports": [], "funcs": [], "classes": [], "doc": "", "main_guard": False}


# ---------- import resolution ----------

def build_python_maps(py_paths: list[str]) -> tuple[dict, dict]:
    full, suffix = {}, {}
    for p in sorted(py_paths, key=lambda x: (x.count("/"), x)):
        parts = p[:-3].split("/")
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if not parts:
            continue
        full[".".join(parts)] = p
        for i in range(len(parts)):
            suffix.setdefault(".".join(parts[i:]), p)
    return full, suffix


def resolve_python(path: str, imp: dict, full: dict, suffix: dict) -> set[str]:
    module, level, names = imp["module"], imp["level"], [n for n in imp["names"] if n != "*"]
    if level:
        pkg = path.split("/")[:-1]
        if level > 1:
            pkg = pkg[: max(len(pkg) - (level - 1), 0)]
        base = ".".join(pkg + ([module] if module else []))
        look = full.get
    else:
        base = module
        look = suffix.get
    cands = [base] if base else []
    cands += [f"{base}.{n}" if base else n for n in names]
    out = set()
    for c in cands:
        target = look(c)
        if target and target != path:
            out.add(target)
    return out


JS_EXTS = [".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".json"]


def resolve_js(path: str, spec: str, pathset: set[str]) -> str | None:
    if spec.startswith("."):
        bases = [posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))]
    elif spec.startswith(("@/", "~/")):
        bases = ["src/" + spec[2:], spec[2:]]
    else:
        return None
    for base in bases:
        if base in pathset:
            return base
        for ext in JS_EXTS:
            if base + ext in pathset:
                return base + ext
        for ext in JS_EXTS:
            if f"{base}/index{ext}" in pathset:
                return f"{base}/index{ext}"
    return None


def js_package(spec: str) -> str | None:
    if spec.startswith((".", "@/", "~/", "/")):
        return None
    parts = spec.split("/")
    return "/".join(parts[:2]) if spec.startswith("@") and len(parts) > 1 else parts[0]


# ---------- briefs without an LLM ----------

def heuristic_brief(f: dict) -> str:
    name = f["path"].rsplit("/", 1)[-1]
    if f.get("doc"):
        first = re.split(r"(?<=[.!?])\s", f["doc"].strip(), maxsplit=1)[0]
        return first[:220]
    bits = []
    if f["kind"] == "code":
        if f.get("classes"):
            bits.append("defines " + ", ".join(f["classes"][:3]))
        top = [fn["name"] for fn in f.get("funcs", []) if not fn["name"].startswith("_")][:4]
        if top:
            bits.append(("with functions " if bits else "defines functions ") + ", ".join(top))
        if f.get("deps"):
            bits.append(f"uses {len(f['deps'])} other file(s) in the repo")
    else:
        return {"README.md": "Project readme", "package.json": "Node dependencies and scripts",
                "requirements.txt": "Python dependencies", "Dockerfile": "Container build instructions",
                "docker-compose.yml": "Multi-container setup"}.get(name, f"{f['language']} file")
    text = "; ".join(bits) if bits else "Source file"
    return f"{f['role']}: {text}".rstrip(": ")


# ---------- main entry ----------

def analyze_repo(root: Path, name: str) -> dict:
    files: list[dict] = []
    texts: dict[str, str] = {}
    code_count = other_count = 0

    for p in sorted(root.rglob("*")):
        if p.is_dir():
            continue
        rel = p.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts) or p.name in SKIP_FILES:
            continue
        ext = p.suffix.lower()
        is_code = ext in LANG
        is_other = ext in OTHER_EXT or p.name in OTHER_NAMES
        if not (is_code or is_other):
            continue
        try:
            if p.stat().st_size > MAX_FILE_BYTES:
                continue
        except OSError:
            continue
        if is_code and code_count >= MAX_CODE_FILES:
            continue
        if is_other and other_count >= MAX_OTHER_FILES:
            continue
        text = read_text(p)
        if text is None:
            continue
        posix = rel.as_posix()
        texts[posix] = text
        code_count += is_code
        other_count += is_other
        files.append({
            "path": posix, "kind": "code" if is_code else "other",
            "language": LANG.get(ext, ext.lstrip(".").upper() or p.name),
            "lines": text.count("\n") + 1, "size": len(text), "role": role_of(posix),
            "group": group_of(posix), "imports_raw": [], "deps": [], "external": [],
            "funcs": [], "classes": [], "doc": "", "entry": False,
        })

    by_path = {f["path"]: f for f in files}
    py_paths = [f["path"] for f in files if f["path"].endswith(".py")]
    full_map, suffix_map = build_python_maps(py_paths)
    pathset = set(by_path)
    stdlib = getattr(sys, "stdlib_module_names", set())
    externals: set[str] = set()

    for f in files:
        if f["kind"] != "code":
            continue
        text = texts[f["path"]]
        ext = Path(f["path"]).suffix.lower()
        if ext == ".py":
            info = parse_python(text)
            deps: set[str] = set()
            for imp in info["imports"]:
                found = resolve_python(f["path"], imp, full_map, suffix_map)
                deps |= found
                top = imp["module"].split(".")[0]
                if not found and imp["level"] == 0 and top and top not in stdlib:
                    externals.add(top)
            f["deps"] = sorted(deps)
            f["imports_raw"] = [("." * i["level"]) + i["module"] for i in info["imports"]][:40]
        elif ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue"}:
            info = parse_js(text)
            deps = set()
            for spec in info["imports"]:
                target = resolve_js(f["path"], spec, pathset)
                if target and target != f["path"] and by_path[target]["kind"] == "code":
                    deps.add(target)
                elif not target:
                    pkg = js_package(spec)
                    if pkg:
                        externals.add(pkg)
            f["deps"] = sorted(deps)
            f["imports_raw"] = info["imports"][:40]
        else:
            info = parse_generic(text)
        f["funcs"], f["classes"], f["doc"] = info["funcs"], info["classes"], info["doc"][:400]
        base = f["path"].rsplit("/", 1)[-1]
        f["entry"] = base in ENTRY_NAMES or info["main_guard"]

    # dependency names declared in manifests (package.json / requirements.txt)
    for f in files:
        base = f["path"].rsplit("/", 1)[-1]
        text = texts.get(f["path"], "")
        if base == "package.json":
            try:
                pkg = json.loads(text)
                externals |= set(pkg.get("dependencies", {})) | set(pkg.get("devDependencies", {}))
            except (json.JSONDecodeError, AttributeError):
                pass
        elif base == "requirements.txt":
            for line in text.splitlines():
                m = re.match(r"\s*([A-Za-z0-9_.\-]+)", line)
                if m and not line.strip().startswith("#"):
                    externals.add(m.group(1).lower())

    stack = sorted({KNOWN_LIBS[x] for x in externals if x in KNOWN_LIBS})
    code_files = [f for f in files if f["kind"] == "code"]
    langs: dict[str, int] = {}
    for f in code_files:
        langs[f["language"]] = langs.get(f["language"], 0) + f["lines"]

    # entry points: flagged files; otherwise the file with most outgoing deps and nobody importing it
    imported = {d for f in code_files for d in f["deps"]}
    if not any(f["entry"] for f in code_files):
        roots = [f for f in code_files if f["path"] not in imported and f["deps"]]
        for f in sorted(roots, key=lambda x: -len(x["deps"]))[:2]:
            f["entry"] = True

    # an entry file that another entry file imports (e.g. index.js -> server.js) is not a separate start point
    flagged = {f["path"] for f in code_files if f["entry"]}
    for f in code_files:
        if f["entry"] and any(f["path"] in by_path[o]["deps"] for o in flagged if o != f["path"]) and len(flagged) > 1:
            f["entry"] = False
            flagged.discard(f["path"])

    readme = next((texts[f["path"]] for f in files if f["path"].lower() in {"readme.md", "readme.txt"}), "")
    for f in files:
        f["brief"] = heuristic_brief(f)

    return {
        "name": name,
        "files": files,
        "entries": [f["path"] for f in code_files if f["entry"]],
        "stack": stack,
        "externals": sorted(externals)[:60],
        "readme": readme[:2500],
        "stats": {
            "files": len(files), "code_files": len(code_files),
            "lines": sum(f["lines"] for f in code_files),
            "languages": dict(sorted(langs.items(), key=lambda kv: -kv[1])),
        },
    }
