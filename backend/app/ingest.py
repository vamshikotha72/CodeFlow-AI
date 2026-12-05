"""Getting a repository onto disk: from an uploaded .zip or a public GitHub URL."""
import io
import os
import re
import shutil
import uuid
import zipfile
from pathlib import Path

import httpx

from .config import DATA_DIR, GITHUB_TOKEN, MAX_ZIP_MB, SKIP_DIRS

MAX_ENTRIES = 20000
MAX_UNCOMPRESSED = 300 * 1024 * 1024

GITHUB_RE = re.compile(r"github\.com[/:]([\w.-]+)/([\w.-]+?)(?:\.git)?(?:/|$|\?|#)")


class IngestError(Exception):
    """Raised with a message that is safe to show to the user."""


def new_repo_dir() -> tuple[str, Path]:
    repo_id = uuid.uuid4().hex[:12]
    dest = DATA_DIR / "repos" / repo_id
    dest.mkdir(parents=True, exist_ok=True)
    return repo_id, dest


def extract_zip(data: bytes, dest: Path) -> Path:
    """Extract safely (no zip-slip, size limits, skips node_modules/.git) and return the repo root."""
    if len(data) > MAX_ZIP_MB * 1024 * 1024:
        raise IngestError(f"Zip is larger than {MAX_ZIP_MB} MB.")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise IngestError("That file is not a valid .zip archive.")

    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES:
        raise IngestError("Zip has too many files.")
    if sum(i.file_size for i in infos) > MAX_UNCOMPRESSED:
        raise IngestError("Zip is too large once extracted.")

    dest_resolved = dest.resolve()
    for info in infos:
        if info.is_dir():
            continue
        parts = Path(info.filename).parts
        if any(p in SKIP_DIRS for p in parts):
            continue
        target = (dest / info.filename).resolve()
        if dest_resolved not in target.parents:
            raise IngestError("Zip contains an unsafe file path.")
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info) as src, open(target, "wb") as out:
            shutil.copyfileobj(src, out)

    entries = [p for p in dest.iterdir()]
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]  # GitHub-style zips wrap everything in one folder
    return dest


async def download_github(url: str) -> tuple[bytes, str]:
    match = GITHUB_RE.search(url.strip() + "/")
    if not match:
        raise IngestError("Enter a GitHub link like https://github.com/owner/repo")
    owner, repo = match.group(1), match.group(2)
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "codeflow-ai"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=90) as client:
            resp = await client.get(f"https://api.github.com/repos/{owner}/{repo}/zipball", headers=headers)
    except httpx.HTTPError:
        raise IngestError("Could not reach GitHub. Check your internet connection.")
    if resp.status_code == 404:
        raise IngestError("Repository not found, or it is private. Only public repos work without a token.")
    if resp.status_code in (401, 403):
        raise IngestError("GitHub refused the request (rate limit?). Add GITHUB_TOKEN to .env or upload a zip instead.")
    if resp.status_code != 200:
        raise IngestError(f"GitHub returned an error ({resp.status_code}).")
    return resp.content, f"{owner}/{repo}"


def remove_dir(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)
