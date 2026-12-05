import asyncio
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from pymongo.errors import PyMongoError

from . import bugs, graph, ingest, insights, llm
from .analyzer import analyze_repo
from .config import CORS_ORIGINS, GEMINI_API_KEY
from .db import init_indexes, outputs, repos

app = FastAPI(title="CodeFlow AI")
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
async def startup():
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set. Add it to backend/.env before starting the server.")
    try:
        await init_indexes()
    except PyMongoError:
        print("WARNING: MongoDB is not reachable. Start it, then retry (see README).")


@app.exception_handler(PyMongoError)
async def mongo_down(_, exc):
    return JSONResponse(status_code=503, content={"detail": "MongoDB is not reachable. Start MongoDB and try again."})


class GithubIn(BaseModel):
    url: str


class BugIn(BaseModel):
    trace: str


# ---------------- helpers ----------------

async def load_repo(repo_id: str) -> dict:
    doc = await repos.find_one({"_id": repo_id})
    if not doc:
        raise HTTPException(404, "Repository not found. Upload it again.")
    return doc


def meta(doc: dict) -> dict:
    a = doc["analysis"]
    return {"id": doc["_id"], "name": doc["name"], "source": doc["source"], "stats": a["stats"],
            "stack": a["stack"], "entries": a["entries"], "ai": llm.available()}


async def cached(repo_id: str, kind: str, producer):
    """Cache expensive AI outputs in MongoDB so each option only costs one LLM call per repo."""
    hit = await outputs.find_one({"repo_id": repo_id, "kind": kind})
    if hit:
        return hit["data"]
    data = await producer()
    await outputs.update_one({"repo_id": repo_id, "kind": kind}, {"$set": {"data": data}}, upsert=True)
    return data


async def create_repo(data: bytes, name: str, source: str) -> dict:
    repo_id, dest = ingest.new_repo_dir()
    try:
        root = await asyncio.to_thread(ingest.extract_zip, data, dest)
        analysis = await asyncio.to_thread(analyze_repo, root, name)
    except ingest.IngestError as exc:
        ingest.remove_dir(dest)
        raise HTTPException(400, str(exc))
    if analysis["stats"]["code_files"] == 0:
        ingest.remove_dir(dest)
        raise HTTPException(400, "No source code files were found in that upload.")
    doc = {"_id": repo_id, "name": name, "source": source, "root": str(root),
           "created_at": datetime.now(timezone.utc), "analysis": analysis}
    await repos.insert_one(doc)
    return meta(doc)


def node_payload(f: dict, layer: int, brief: str) -> dict:
    return {"id": f["path"], "label": f["path"].rsplit("/", 1)[-1], "path": f["path"], "group": f["group"],
            "role": f["role"], "layer": layer, "lines": f["lines"], "brief": brief}


async def get_briefs(repo_id: str, analysis: dict) -> dict[str, str]:
    """Use AI briefs if already generated, otherwise the free static ones (never triggers an LLM call)."""
    hit = await outputs.find_one({"repo_id": repo_id, "kind": "files"})
    if hit:
        return hit["data"]["briefs"]
    return {f["path"]: f["brief"] for f in analysis["files"]}


# ---------------- upload ----------------

@app.post("/api/repos/zip")
async def upload_zip(file: UploadFile = File(...)):
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(400, "Please upload a .zip file.")
    data = await file.read()
    return await create_repo(data, Path(file.filename).stem, "zip")


@app.post("/api/repos/github")
async def import_github(body: GithubIn):
    try:
        data, name = await ingest.download_github(body.url)
    except ingest.IngestError as exc:
        raise HTTPException(400, str(exc))
    return await create_repo(data, name, "github")


@app.get("/api/repos/{repo_id}")
async def get_repo(repo_id: str):
    return meta(await load_repo(repo_id))


# ---------------- option 6: project summary ----------------

@app.get("/api/repos/{repo_id}/summary")
async def get_summary(repo_id: str):
    doc = await load_repo(repo_id)

    async def produce():
        text, ai = await insights.summary(doc["analysis"], Path(doc["root"]))
        return {"markdown": text, "ai": ai}

    return await cached(repo_id, "summary", produce)


# ---------------- option 2: code explanation ----------------

@app.get("/api/repos/{repo_id}/explanation")
async def get_explanation(repo_id: str):
    doc = await load_repo(repo_id)

    async def produce():
        text, ai = await insights.explanation(doc["analysis"], Path(doc["root"]))
        return {"markdown": text, "ai": ai}

    return await cached(repo_id, "explanation", produce)


# ---------------- option 3: what each file does ----------------

@app.get("/api/repos/{repo_id}/files")
async def get_files(repo_id: str):
    doc = await load_repo(repo_id)

    async def produce():
        briefs, ai = await insights.file_briefs(doc["analysis"], Path(doc["root"]))
        return {"briefs": briefs, "ai": ai}

    data = await cached(repo_id, "files", produce)
    rows = [{"path": f["path"], "language": f["language"], "lines": f["lines"], "role": f["role"],
             "kind": f["kind"], "brief": data["briefs"].get(f["path"], f["brief"])} for f in doc["analysis"]["files"]]
    return {"files": rows, "ai": data["ai"]}


# ---------------- option 1: architecture ----------------

@app.get("/api/repos/{repo_id}/architecture")
async def get_architecture(repo_id: str):
    doc = await load_repo(repo_id)
    a = doc["analysis"]
    adj, radj = graph.build_adj(a["files"])
    layers = graph.bfs_layers(adj, a["entries"])
    fallback_layer = (max(layers.values()) + 1) if layers else 0
    chosen = graph.pick_nodes(adj, radj, a["entries"], limit=70)
    by_path = {f["path"]: f for f in a["files"]}
    briefs = await get_briefs(repo_id, a)

    async def produce():
        text, ai = await insights.architecture_text(a, Path(doc["root"]))
        return {"markdown": text, "ai": ai}

    text = await cached(repo_id, "architecture", produce)
    nodes = [node_payload(by_path[p], layers.get(p, fallback_layer), briefs.get(p, "")) for p in chosen]
    return {
        "nodes": nodes,
        "edges": graph.induced_edges(adj, set(chosen)),
        "entries": a["entries"],
        "cycles": graph.find_cycles(adj)[:5],
        "hidden": len([p for p in adj if adj[p] or radj[p]]) - len(chosen),
        "text": text,
    }


# ---------------- option 4: code-flow animation ----------------

@app.get("/api/repos/{repo_id}/flow")
async def get_flow(repo_id: str):
    doc = await load_repo(repo_id)
    a = doc["analysis"]
    adj, radj = graph.build_adj(a["files"])
    steps = graph.bfs_steps(adj, a["entries"], limit=60)
    if not steps:
        raise HTTPException(422, "No import relationships were found, so there is no flow to animate.")
    by_path = {f["path"]: f for f in a["files"]}
    briefs = await get_briefs(repo_id, a)
    ids = {s["node"] for s in steps}
    for s in steps:
        s["note"] = briefs.get(s["node"], "")
        s["label"] = (f"Starts here: {s['node']}" if s["from"] is None else f"{s['from'].rsplit('/', 1)[-1]} imports {s['node'].rsplit('/', 1)[-1]}")
    return {
        "nodes": [node_payload(by_path[p], next(s["depth"] for s in steps if s["node"] == p), briefs.get(p, "")) for p in ids],
        "edges": graph.induced_edges(adj, ids),
        "steps": steps,
        "truncated": len(steps) >= 60,
    }


# ---------------- option 5: bug location animation ----------------

@app.post("/api/repos/{repo_id}/bug")
async def locate_bug(repo_id: str, body: BugIn):
    text = body.trace.strip()
    if len(text) < 10:
        raise HTTPException(400, "Paste an error message, stack trace, or a description of the bug.")
    doc = await load_repo(repo_id)
    a, root = doc["analysis"], Path(doc["root"])
    adj, radj = graph.build_adj(a["files"])
    by_path = {f["path"]: f for f in a["files"]}
    by_base: dict[str, list[str]] = {}
    for p in by_path:
        by_base.setdefault(p.rsplit("/", 1)[-1], []).append(p)

    frames = bugs.parse_trace(text, by_base)
    mode = "trace"
    if not frames:
        mode = "search"
        ranked = bugs.suspects(text, a["files"], root)
        if not ranked:
            raise HTTPException(422, "Could not connect that text to any file. Paste the full stack trace, or mention function or file names.")
        frames = [{"path": p, "line": None, "func": None} for p in reversed(ranked)]  # least -> most suspicious

    ai = await insights.explain_bug(text, frames, root, by_path, mode)
    if ai and ai.get("culprit_file") in [fr["path"] for fr in frames]:
        cut = [fr["path"] for fr in frames].index(ai["culprit_file"])
        frames = frames[: cut + 1]
        if isinstance(ai.get("culprit_line"), int):
            frames[-1]["line"] = ai["culprit_line"]
    culprit = frames[-1]

    steps = []
    for i, fr in enumerate(frames):
        last = i == len(frames) - 1
        where = f"line {fr['line']}" if fr.get("line") else "this file"
        fn = f" in {fr['func']}()" if fr.get("func") else ""
        steps.append({
            "node": fr["path"], "from": frames[i - 1]["path"] if i else None, "line": fr.get("line"),
            "label": (("Likely bug: " if mode == "search" else "The error is raised: ") if last else ("Call passes through: " if mode == "trace" else "Related file: ")) + fr["path"],
            "note": f"{where}{fn}", "culprit": last,
        })

    impacted = graph.blast_radius(radj, culprit["path"])
    on_path = {fr["path"] for fr in frames}
    ids = on_path | set(impacted)
    nodes = []
    for i, fr in enumerate(frames):
        nodes.append({**node_payload(by_path[fr["path"]], i, by_path[fr["path"]]["brief"]), "kind": "culprit" if i == len(frames) - 1 else "path"})
    for p in impacted:
        if p not in on_path:
            nodes.append({**node_payload(by_path[p], len(frames), by_path[p]["brief"]), "kind": "impacted"})

    explanation = f"**What went wrong**\n\n{ai['what_went_wrong']}\n\n**How to fix it**\n\n{ai.get('how_to_fix', '')}"
    return {
        "mode": mode, "nodes": nodes, "edges": graph.induced_edges(adj, ids), "steps": steps,
        "culprit": culprit["path"], "snippet": bugs.snippet(root, culprit["path"], culprit.get("line")),
        "explanation": explanation, "impacted": [p for p in impacted if p not in on_path], "ai": True,
    }
