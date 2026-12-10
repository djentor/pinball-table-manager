#!/usr/bin/env python3
"""Pinball Table Manager: small web server.

Serves the UI and reads/writes plain YAML data files.

Two storage modes:
  * local  (default): data lives in the folder that contains `manager/` (your PINBALL folder).
  * github: data lives in a GitHub repo and every save is a commit. Used on Cloud Run.

Environment variables:
  TM_BACKEND       local | github                     (default local)
  TM_REPO          owner/name of the data repo        (github mode)
  TM_BRANCH        branch to read and commit to       (default main)
  GITHUB_TOKEN     token with contents read/write on TM_REPO (github mode)
  TM_ASSET_ROOT    optional local folder for big files (images, STLs). Defaults to the PINBALL
                   folder in local mode. Lets the Mac app read data from GitHub but still open
                   and scan local asset folders.
  PORT             port to listen on (Cloud Run sets this)

    python3 server.py                 # local mode at http://127.0.0.1:8420
"""
import argparse
import base64
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML is missing. Run ./start.command, or: pip3 install pyyaml")

HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
LOCAL_ROOT = HERE.parent  # the PINBALL folder when run from the Mac

SECTIONS = {"table", "hardware", "rules", "visuals", "sim"}
DEFAULTS = {"table": {}, "hardware": {"items": []}, "rules": {"modes": []}, "visuals": {"links": []}, "sim": {"settings": {}, "components": [], "logic": {}}}
STORES = {"notes": "planner/notes.yaml", "tasks": "planner/tasks.yaml"}
RESOURCES = "resources/resources.yaml"

ASSET_TYPES = {
    "image": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".heic"},
    "video": {".mp4", ".mov", ".webm", ".m4v", ".avi"},
    "audio": {".wav", ".mp3", ".ogg", ".flac", ".aiff", ".m4a"},
    "3d": {".stl", ".3mf", ".step", ".stp", ".obj", ".f3d", ".sldprt", ".blend", ".glb", ".gltf"},
    "cad": {".dxf", ".svg", ".ai", ".eps", ".dwg"},
    "doc": {".md", ".pdf", ".txt", ".docx"},
    "font": {".ttf", ".otf", ".woff", ".woff2"},
    "code": {".py", ".yaml", ".yml", ".gd", ".tscn", ".json", ".html"},
}
SKIP_DIRS = {"__pycache__", ".git", "node_modules", ".venv", ".claude", ".cache"}
MAX_ASSETS = 800


def asset_kind(name):
    ext = os.path.splitext(name)[1].lower()
    return next((k for k, exts in ASSET_TYPES.items() if ext in exts), None)


def clean_rel(rel: str) -> str:
    """Normalise a relative path and refuse anything that escapes the root."""
    parts = []
    for p in str(rel or "").replace("\\", "/").split("/"):
        if p in ("", "."):
            continue
        if p == ".." or p.startswith(".git"):
            raise ValueError("bad path")
        parts.append(p)
    return "/".join(parts)


# ---------------------------------------------------------------- storage backends

class LocalStore:
    kind = "local"

    def __init__(self, root: Path):
        self.root = root.resolve()

    def _p(self, rel):
        p = (self.root / clean_rel(rel)).resolve()
        if p != self.root and self.root not in p.parents:
            raise ValueError("path outside data folder")
        return p

    def read_text(self, rel):
        p = self._p(rel)
        return p.read_text(encoding="utf-8") if p.is_file() else None

    def write_text(self, rel, text, message="", author=""):
        p = self._p(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, p)

    def exists(self, rel):
        return self._p(rel).exists()

    def list_dirs(self, rel):
        p = self._p(rel)
        if not p.is_dir():
            return []
        return sorted(d.name for d in p.iterdir() if d.is_dir() and not d.name.startswith("."))

    def file_path(self, rel):
        p = self._p(rel)
        return p if p.is_file() else None

    def read_bytes(self, rel):
        p = self.file_path(rel)
        return p.read_bytes() if p else None

    def walk_files(self, rel):
        base = self._p(rel)
        if not base.is_dir():
            return
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
            for fn in sorted(filenames):
                if fn.startswith("."):
                    continue
                p = Path(dirpath) / fn
                try:
                    size = p.stat().st_size
                except OSError:
                    size = 0
                yield str(p.relative_to(self.root)).replace("\\", "/"), size


class GitHubStore:
    """Reads and writes files in a GitHub repo through the REST API. Each write is a commit."""
    kind = "github"
    API = "https://api.github.com"

    def __init__(self, repo, branch, token):
        if not repo or not token:
            sys.exit("github mode needs TM_REPO and GITHUB_TOKEN")
        self.repo, self.branch, self.token = repo, branch, token
        self._lock = threading.Lock()
        self._tree = None          # {path: {"sha", "size", "type"}}
        self._tree_at = 0.0
        self._blobs = {}           # sha -> bytes

    def _req(self, method, url, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "pinball-table-manager",
        })
        with urllib.request.urlopen(req, timeout=30) as r:
            payload = r.read()
        return json.loads(payload) if payload else {}

    def tree(self, fresh=False):
        with self._lock:
            if fresh or self._tree is None or time.time() - self._tree_at > 20:
                t = self._req("GET", f"{self.API}/repos/{self.repo}/git/trees/{urllib.parse.quote(self.branch)}?recursive=1")
                self._tree = {e["path"]: e for e in t.get("tree", [])}
                self._tree_at = time.time()
            return self._tree

    def read_bytes(self, rel):
        rel = clean_rel(rel)
        e = self.tree().get(rel)
        if not e or e["type"] != "blob":
            return None
        if e["sha"] not in self._blobs:
            b = self._req("GET", f"{self.API}/repos/{self.repo}/git/blobs/{e['sha']}")
            self._blobs[e["sha"]] = base64.b64decode(b["content"]) if b.get("encoding") == "base64" else b["content"].encode()
        return self._blobs[e["sha"]]

    def read_text(self, rel):
        b = self.read_bytes(rel)
        return b.decode("utf-8") if b is not None else None

    def write_text(self, rel, text, message="", author=""):
        rel = clean_rel(rel)
        content = text.encode("utf-8")
        msg = message or f"Update {rel}"
        if author:
            msg += f"\n\nEdited in Table Manager by {author}"
        for attempt in range(2):
            e = self.tree(fresh=attempt > 0).get(rel)
            body = {"message": msg, "content": base64.b64encode(content).decode(), "branch": self.branch}
            if e:
                body["sha"] = e["sha"]
            try:
                r = self._req("PUT", f"{self.API}/repos/{self.repo}/contents/{urllib.parse.quote(rel)}", body)
            except urllib.error.HTTPError as err:
                if err.code in (409, 422) and attempt == 0:
                    continue  # the file changed underneath us; refresh the sha and retry once
                raise
            sha = r["content"]["sha"]
            with self._lock:
                self._blobs[sha] = content
                if self._tree is not None:
                    self._tree[rel] = {"path": rel, "sha": sha, "size": len(content), "type": "blob"}
                    parts = rel.split("/")
                    for i in range(1, len(parts)):  # make new folders visible before the next tree refresh
                        d = "/".join(parts[:i])
                        self._tree.setdefault(d, {"path": d, "sha": "", "type": "tree"})
            return

    def exists(self, rel):
        rel = clean_rel(rel)
        t = self.tree()
        return rel in t or any(p.startswith(rel + "/") for p in t)

    def list_dirs(self, rel):
        rel = clean_rel(rel)
        prefix = rel + "/" if rel else ""
        out = set()
        for p, e in self.tree().items():
            if e["type"] == "tree" and p.startswith(prefix) and "/" not in p[len(prefix):]:
                out.add(p[len(prefix):])
        return sorted(out)

    def file_path(self, rel):
        return None

    def walk_files(self, rel):
        rel = clean_rel(rel)
        prefix = rel + "/" if rel else ""
        for p, e in sorted(self.tree().items()):
            if e["type"] == "blob" and p.startswith(prefix):
                if any(part in SKIP_DIRS or part.startswith(".") for part in p.split("/")):
                    continue
                yield p, e.get("size", 0)


BACKEND = os.environ.get("TM_BACKEND", "local").lower()
if BACKEND == "github":
    DATA = GitHubStore(os.environ.get("TM_REPO", ""), os.environ.get("TM_BRANCH", "main"), os.environ.get("GITHUB_TOKEN", ""))
else:
    DATA = LocalStore(LOCAL_ROOT)

ON_CLOUD = bool(os.environ.get("K_SERVICE"))  # set by Cloud Run
_asset_root = os.environ.get("TM_ASSET_ROOT") or ("" if ON_CLOUD else str(LOCAL_ROOT))
ASSETS = LocalStore(Path(_asset_root)) if _asset_root and Path(_asset_root).is_dir() else None


# ---------------------------------------------------------------- data helpers

def read_yaml(rel, default):
    text = DATA.read_text(rel)
    if text is None:
        return json.loads(json.dumps(default))
    data = yaml.safe_load(text)
    return data if data is not None else json.loads(json.dumps(default))


def write_yaml(rel, data, message="", author=""):
    text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)
    DATA.write_text(rel, text, message, author)


def table_dir(table_id: str) -> str:
    if table_id == "core":
        return "core"
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", table_id or ""):
        raise ValueError("bad table id")
    return f"tables/{table_id}"


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "table"


def hardware_stats(hw):
    items = hw.get("items") or []
    total = to_buy = 0.0
    unpriced = 0
    for it in items:
        cost = it.get("unit_cost")
        qty = it.get("qty") or 1
        if cost in (None, ""):
            unpriced += 1
            continue
        try:
            line = float(cost) * float(qty)
        except (TypeError, ValueError):
            unpriced += 1
            continue
        total += line
        if (it.get("status") or "") == "to buy":
            to_buy += line
    return {"parts": len(items), "total": round(total, 2), "to_buy": round(to_buy, 2), "unpriced": unpriced}


def load_table(table_id: str, full=False, tasks=None):
    d = table_dir(table_id)
    text = DATA.read_text(f"{d}/table.yaml")
    if text is None:
        return None
    t = yaml.safe_load(text) or {}
    t["id"] = table_id
    hw = read_yaml(f"{d}/hardware.yaml", DEFAULTS["hardware"])
    rules = read_yaml(f"{d}/rules.yaml", DEFAULTS["rules"])
    if tasks is None:
        tasks = read_yaml(STORES["tasks"], {"tasks": []}).get("tasks") or []
    open_tasks = sum(1 for x in tasks if x.get("table") == table_id and not x.get("done"))
    t["stats"] = {**hardware_stats(hw), "modes": len(rules.get("modes") or []), "open_tasks": open_tasks}
    if not full:
        return t
    return {
        "table": t,
        "hardware": hw,
        "rules": rules,
        "visuals": read_yaml(f"{d}/visuals.yaml", DEFAULTS["visuals"]),
        "sim": read_yaml(f"{d}/sim.yaml", DEFAULTS["sim"]),
        "folder": d,
    }


def list_tables():
    tasks = read_yaml(STORES["tasks"], {"tasks": []}).get("tasks") or []
    out = []
    for name in DATA.list_dirs("tables"):
        t = load_table(name, tasks=tasks) if re.fullmatch(r"[a-z0-9][a-z0-9-]*", name) else None
        if t:
            out.append(t)
    return out, tasks


def scan_assets(table_folder, rel_folders):
    """Files from local asset folders (when this server can see them) plus the table's own repo folder."""
    seen, assets = set(), []

    def add(store, rel, source):
        if not rel:
            return False
        try:
            for path, size in store.walk_files(rel):
                kind = asset_kind(path)
                if not kind or path in seen or path.endswith(".yaml"):
                    continue
                seen.add(path)
                assets.append({"path": path, "name": path.rsplit("/", 1)[-1], "type": kind, "size": size,
                               "folder": path.rsplit("/", 1)[0] if "/" in path else "", "source": source})
                if len(assets) >= MAX_ASSETS:
                    return True
        except (ValueError, OSError):
            pass
        return False

    if ASSETS:
        for rel in rel_folders:
            if add(ASSETS, rel, "local"):
                return assets, True
    if not isinstance(DATA, LocalStore) and add(DATA, table_folder, "repo"):
        return assets, True
    return assets, False


# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "TableManager/0.2"

    def log_message(self, fmt, *args):
        if not QUIET:
            sys.stderr.write("  %s\n" % (fmt % args))

    def user(self):
        # Google IAP on Cloud Run sets this, e.g. "accounts.google.com:me@gmail.com"
        u = self.headers.get("X-Goog-Authenticated-User-Email", "")
        return u.split(":", 1)[-1]

    def send_json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, status, msg):
        self.send_json({"error": msg}, status)

    def send_bytes(self, data: bytes, name: str):
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, max-age=300")
        self.end_headers()
        self.wfile.write(data)

    def send_path(self, path):
        if not path or not path.is_file():
            return self.send_error_json(404, "not found")
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(path.stat().st_size))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        with path.open("rb") as f:
            while chunk := f.read(1 << 16):
                self.wfile.write(chunk)

    def read_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n).decode("utf-8")) if n else {}

    def same_origin(self):
        origin = self.headers.get("Origin")
        if not origin:
            return True
        return urllib.parse.urlparse(origin).netloc == self.headers.get("Host", "")

    def parts(self):
        url = urllib.parse.urlparse(self.path)
        return [urllib.parse.unquote(p) for p in url.path.strip("/").split("/") if p]

    def do_GET(self):
        parts = self.parts()
        try:
            if not parts:
                return self.send_path(STATIC / "index.html")
            if parts[0] == "static":
                p = (STATIC / "/".join(parts[1:])).resolve()
                if STATIC not in p.parents:
                    return self.send_error_json(403, "nope")
                return self.send_path(p)
            if parts[0] == "files":
                rel = clean_rel("/".join(parts[1:]))
                if ASSETS and ASSETS.file_path(rel):
                    return self.send_path(ASSETS.file_path(rel))
                if not isinstance(DATA, LocalStore):
                    data = DATA.read_bytes(rel)
                    if data is not None:
                        return self.send_bytes(data, rel)
                return self.send_error_json(404, "not found")
            if parts[0] != "api":
                return self.send_path(STATIC / "index.html")
            api = parts[1:]
            if api == ["info"]:
                where = str(DATA.root) if isinstance(DATA, LocalStore) else f"github.com/{DATA.repo}"
                return self.send_json({"root": where, "backend": DATA.kind, "local_files": bool(ASSETS),
                                       "can_open": bool(ASSETS) and not ON_CLOUD,
                                       "user": self.user(), "platform": sys.platform})
            if api == ["tables"]:
                tables, tasks = list_tables()
                return self.send_json({"tables": tables, "core": load_table("core", tasks=tasks)})
            if len(api) == 2 and api[0] == "tables":
                data = load_table(api[1], full=True)
                return self.send_json(data) if data else self.send_error_json(404, "table not found")
            if len(api) == 3 and api[0] == "tables" and api[2] == "assets":
                data = load_table(api[1], full=True)
                if not data:
                    return self.send_error_json(404, "table not found")
                t = data["table"]
                folders = [f for f in [t.get("resources_folder")] + list(t.get("extra_folders") or []) if f]
                assets, capped = scan_assets(data["folder"], folders)
                return self.send_json({"assets": assets, "capped": capped, "folders": folders,
                                       "local_files": bool(ASSETS)})
            if api == ["resources"]:
                return self.send_json(read_yaml(RESOURCES, {"resources": []}))
            if len(api) == 2 and api[0] == "store" and api[1] in STORES:
                return self.send_json(read_yaml(STORES[api[1]], {api[1]: []}))
            return self.send_error_json(404, "unknown endpoint")
        except ValueError as e:
            return self.send_error_json(400, str(e))
        except urllib.error.HTTPError as e:
            return self.send_error_json(502, f"GitHub error {e.code}")
        except urllib.error.URLError as e:
            return self.send_error_json(502, f"Can't reach GitHub: {e.reason}")

    def do_PUT(self):
        if not self.same_origin():
            return self.send_error_json(403, "cross-origin write refused")
        parts = self.parts()
        try:
            body = self.read_body()
            data = body.get("data")
            if not isinstance(data, dict):
                return self.send_error_json(400, "data must be an object")
            if len(parts) == 4 and parts[:2] == ["api", "tables"] and parts[3] in SECTIONS:
                d = table_dir(parts[2])
                if DATA.read_text(f"{d}/table.yaml") is None:
                    return self.send_error_json(404, "table not found")
                if parts[3] == "table":
                    data.pop("id", None)
                    data.pop("stats", None)
                write_yaml(f"{d}/{parts[3]}.yaml", data, f"{parts[2]}: update {parts[3]}", self.user())
                return self.send_json({"ok": True})
            if parts == ["api", "resources"]:
                write_yaml(RESOURCES, data, "Update resources", self.user())
                return self.send_json({"ok": True})
            if len(parts) == 3 and parts[:2] == ["api", "store"] and parts[2] in STORES:
                if not isinstance(data.get(parts[2]), list):
                    return self.send_error_json(400, f"data.{parts[2]} must be a list")
                write_yaml(STORES[parts[2]], data, f"Update {parts[2]}", self.user())
                return self.send_json({"ok": True})
            return self.send_error_json(404, "unknown endpoint")
        except (ValueError, json.JSONDecodeError) as e:
            return self.send_error_json(400, str(e))
        except urllib.error.HTTPError as e:
            return self.send_error_json(502, f"GitHub refused the save ({e.code})")
        except urllib.error.URLError as e:
            return self.send_error_json(502, f"Can't reach GitHub: {e.reason}")

    def do_POST(self):
        if not self.same_origin():
            return self.send_error_json(403, "cross-origin write refused")
        parts = self.parts()
        try:
            body = self.read_body()
            if parts == ["api", "tables"]:
                name = (body.get("name") or "").strip()
                if not name:
                    return self.send_error_json(400, "name required")
                base = slugify(name)
                slug, n = base, 2
                while slug == "core" or DATA.exists(f"tables/{slug}"):
                    slug, n = f"{base}-{n}", n + 1
                d = f"tables/{slug}"
                who = self.user()
                write_yaml(f"{d}/table.yaml", {
                    "name": name, "tagline": body.get("tagline") or "", "description": body.get("description") or "",
                    "tags": body.get("tags") or [], "version": "0.1.0", "status": "Concept",
                    "resources_folder": "", "code_repo": "", "mockup": "", "links": [], "decisions": [],
                }, f"New table: {name}", who)
                for sec in ("hardware", "rules", "visuals"):
                    write_yaml(f"{d}/{sec}.yaml", DEFAULTS[sec], f"{slug}: start {sec}", who)
                return self.send_json({"ok": True, "id": slug})
            if parts == ["api", "open"]:
                if not ASSETS or ON_CLOUD:
                    return self.send_error_json(501, "Opening files only works in the app on your Mac")
                p = ASSETS._p(body.get("path") or "")
                if not p.exists():
                    return self.send_error_json(404, "That file or folder isn't on this computer")
                if sys.platform == "darwin":
                    cmd = ["open", "-R", str(p)] if body.get("reveal") else ["open", str(p)]
                elif sys.platform.startswith("win"):
                    cmd = ["explorer", str(p)]
                else:
                    cmd = ["xdg-open", str(p)]
                try:
                    subprocess.Popen(cmd)
                except FileNotFoundError:
                    return self.send_error_json(501, "no file opener on this system")
                return self.send_json({"ok": True})
            return self.send_error_json(404, "unknown endpoint")
        except (ValueError, json.JSONDecodeError) as e:
            return self.send_error_json(400, str(e))
        except urllib.error.HTTPError as e:
            return self.send_error_json(502, f"GitHub refused the save ({e.code})")
        except urllib.error.URLError as e:
            return self.send_error_json(502, f"Can't reach GitHub: {e.reason}")


QUIET = False


def main():
    global QUIET
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8420)))
    ap.add_argument("--host", default="0.0.0.0" if ON_CLOUD else "127.0.0.1")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    QUIET = args.quiet
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Pinball Table Manager running at http://{args.host}:{args.port}")
    print(f"Data: {DATA.kind} ({getattr(DATA, 'repo', None) or getattr(DATA, 'root', '')})")
    print(f"Local files: {ASSETS.root if ASSETS else 'none'}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
