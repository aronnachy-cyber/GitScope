from __future__ import annotations

import io
import json
import os
import re
import zipfile
from collections import Counter
from pathlib import PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from flask import Flask, jsonify, render_template, request

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024
MAX_FILES = 2500
MAX_FILE_BYTES = 700_000
SKIP_DIRS = {".git", ".github", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", ".next", ".idea"}
LANGUAGES = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".html": "HTML", ".css": "CSS", ".scss": "SCSS",
    ".java": "Java", ".kt": "Kotlin", ".go": "Go", ".rs": "Rust", ".c": "C",
    ".h": "C/C++", ".cpp": "C++", ".cs": "C#", ".php": "PHP", ".rb": "Ruby",
    ".swift": "Swift", ".dart": "Dart", ".json": "JSON", ".md": "Markdown",
    ".yml": "YAML", ".yaml": "YAML", ".toml": "TOML", ".xml": "XML",
    ".sh": "Shell", ".sql": "SQL", ".vue": "Vue", ".svelte": "Svelte",
}

def normalize_path(path: str) -> str:
    path = path.replace("\\", "/").lstrip("/")
    parts = [p for p in PurePosixPath(path).parts if p not in ("", ".", "..")]
    return "/".join(parts)

def ignored(path: str) -> bool:
    return any(part in SKIP_DIRS for part in PurePosixPath(path).parts)

def build_result(repo_name: str, entries: list[dict]) -> dict:
    files = []
    total_bytes = 0
    for item in entries[:MAX_FILES]:
        path = normalize_path(item.get("path", ""))
        if not path or ignored(path) or item.get("type") == "tree":
            continue
        size = max(0, int(item.get("size", 0) or 0))
        total_bytes += size
        ext = PurePosixPath(path).suffix.lower()
        files.append({"path": path, "name": PurePosixPath(path).name, "size": size,
                      "language": LANGUAGES.get(ext, "Other"), "sha": item.get("sha", "")})
    files.sort(key=lambda x: x["path"].lower())
    counts = Counter(f["language"] for f in files if f["language"] != "Other")
    languages = [{"name": k, "files": v} for k, v in counts.most_common(10)]
    return {"repo": repo_name, "files": files, "file_count": len(files),
            "folder_count": len({"/".join(f["path"].split("/")[:-1][ :i])
                                 for f in files for i in range(1, len(f["path"].split("/")))}),
            "total_bytes": total_bytes, "languages": languages,
            "largest": sorted(files, key=lambda x: x["size"], reverse=True)[:8]}

def github_repo(url: str) -> tuple[str, str]:
    match = re.match(r"^(?:https?://)?(?:www\.)?github\.com/([^/]+)/([^/#?]+)", url.strip(), re.I)
    if not match:
        raise ValueError("Enter a valid GitHub repository URL, e.g. https://github.com/owner/repo")
    owner, repo = match.group(1), match.group(2).removesuffix(".git")
    if owner in (".", "..") or repo in (".", ".."):
        raise ValueError("Invalid repository URL.")
    return owner, repo

def github_json(url: str):
    req = Request(url, headers={"User-Agent": "GitScope/1.0", "Accept": "application/vnd.github+json"})
    with urlopen(req, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))

@app.get("/")
def index():
    return render_template("index.html")

@app.get("/health")
def health():
    return {"status": "ok", "service": "GitScope"}

@app.post("/api/analyze/github")
def analyze_github():
    try:
        owner, repo = github_repo(request.json.get("url", ""))
        meta = github_json(f"https://api.github.com/repos/{owner}/{repo}")
        branch = meta.get("default_branch", "main")
        tree = github_json(f"https://api.github.com/repos/{owner}/{repo}/git/trees/{branch}?recursive=1")
        if tree.get("truncated"):
            return jsonify(error="This repository is too large for a complete tree scan. Try a smaller repository."), 413
        entries = tree.get("tree", [])
        result = build_result(f"{owner}/{repo}", entries)
        result["description"] = meta.get("description") or "No description provided."
        result["branch"] = branch
        result["github_url"] = meta.get("html_url")
        result["stars"] = meta.get("stargazers_count", 0)
        result["source"] = "github"
        return jsonify(result)
    except HTTPError as e:
        if e.code == 404:
            return jsonify(error="Repository not found, or it is private. GitScope currently supports public repositories."), 404
        if e.code == 403:
            return jsonify(error="GitHub API rate limit reached. Please try again later."), 429
        return jsonify(error=f"GitHub returned an error ({e.code})."), 502
    except (ValueError, AttributeError, TypeError) as e:
        return jsonify(error=str(e)), 400
    except (URLError, TimeoutError):
        return jsonify(error="Could not reach GitHub. Check your connection and try again."), 502

@app.post("/api/analyze/zip")
def analyze_zip():
    upload = request.files.get("archive")
    if not upload or not upload.filename.lower().endswith(".zip"):
        return jsonify(error="Choose a .zip archive of your local repository."), 400
    try:
        raw = upload.read()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = []
            for info in archive.infolist():
                path = normalize_path(info.filename)
                if not path or info.is_dir() or ignored(path):
                    continue
                if len(entries) >= MAX_FILES:
                    break
                entries.append({"path": path, "size": info.file_size, "type": "blob"})
        result = build_result(upload.filename.rsplit(".", 1)[0], entries)
        result["description"] = "Uploaded local repository archive"
        result["branch"] = "Local ZIP"
        result["source"] = "local"
        return jsonify(result)
    except zipfile.BadZipFile:
        return jsonify(error="That file is not a valid ZIP archive."), 400

@app.post("/api/file")
def file_preview():
    data = request.get_json(silent=True) or {}
    source, path = data.get("source"), normalize_path(data.get("path", ""))
    if not path or ignored(path):
        return jsonify(error="Invalid file path."), 400
    if source == "github":
        try:
            owner, repo = github_repo(data.get("url", ""))
            branch = data.get("branch", "main")
            meta = github_json(f"https://api.github.com/repos/{owner}/{repo}/contents/{path}?ref={branch}")
            if meta.get("type") != "file" or meta.get("size", 0) > MAX_FILE_BYTES:
                return jsonify(error="This file is too large or cannot be previewed."), 413
            import base64
            content = base64.b64decode(meta["content"]).decode("utf-8", errors="replace")
            return jsonify(path=path, content=content[:MAX_FILE_BYTES])
        except Exception:
            return jsonify(error="Could not load this file from GitHub."), 404
    return jsonify(error="Local ZIP file preview is not available yet. File tree and statistics are ready."), 400

@app.errorhandler(413)
def too_large(_):
    return jsonify(error="Upload is too large. Maximum ZIP size is 30 MB."), 413

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
