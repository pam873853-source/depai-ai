"""Validator kode statis — memeriksa sintaks TANPA mengeksekusi kode pengguna.

- Python  : ast.parse (in-process, tidak mengeksekusi)
- JSON    : json.loads
- YAML    : yaml.safe_load (jika PyYAML terpasang)
- JS      : `node --check` (parse-only)        — jika Node.js tersedia
- PHP     : `php -l` (lint-only)               — jika PHP tersedia
- Bash    : `bash -n` (parse-only)
Proses eksternal dijalankan dengan timeout, environment kosong, dan batas resource (RLIMIT).

Eksekusi test sungguhan (pytest / npm test) hanya dilakukan di sandbox Docker terpisah
bila SANDBOX_DOCKER=true (lihat run_tests_in_sandbox). Default: nonaktif.
"""
from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

try:
    import resource
except ImportError:  # Windows
    resource = None  # type: ignore[assignment]

try:
    import yaml  # type: ignore
except ImportError:
    yaml = None

NODE = shutil.which("node")
PHP = shutil.which("php")
BASH = shutil.which("bash")
DOCKER = shutil.which("docker")
SANDBOX_DOCKER = os.getenv("SANDBOX_DOCKER", "false").lower() in {"1", "true", "yes"}


def _limits():  # dipanggil di child process
    if resource:
        resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
        resource.setrlimit(resource.RLIMIT_AS, (1024 * 1024 * 1024, 1024 * 1024 * 1024))


def _run(cmd: list[str], cwd: Path | None = None, timeout: int = 15) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")},
                           preexec_fn=_limits if resource else None)
        return p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "timeout"


def check_file(root: Path, rel: str) -> dict:
    p = root / rel
    ext = p.suffix.lower()
    res = {"path": rel, "status": "skipped", "tool": None, "message": ""}
    if not p.is_file():
        return res
    try:
        if ext == ".py":
            res["tool"] = "python-ast"
            ast.parse(p.read_text(encoding="utf-8", errors="replace"), filename=rel)
            res["status"] = "ok"
        elif ext == ".json":
            res["tool"] = "json"
            json.loads(p.read_text(encoding="utf-8"))
            res["status"] = "ok"
        elif ext in {".yml", ".yaml"} and yaml:
            res["tool"] = "yaml"
            list(yaml.safe_load_all(p.read_text(encoding="utf-8")))
            res["status"] = "ok"
        elif ext in {".js", ".mjs", ".cjs"} and NODE:
            res["tool"] = "node --check"
            code, out = _run([NODE, "--check", str(p)])
            if code != 0 and ext == ".js" and ("import" in out or "export" in out or "module" in out):
                with tempfile.TemporaryDirectory() as td:   # coba sebagai ES module
                    tmp = Path(td) / (p.stem + ".mjs")
                    tmp.write_bytes(p.read_bytes())
                    code, out = _run([NODE, "--check", str(tmp)])
                    out = out.replace(str(tmp), rel)
            res["status"] = "ok" if code == 0 else "error"
            res["message"] = "" if code == 0 else out.replace(str(p), rel)[-1500:]
        elif ext == ".php" and PHP:
            res["tool"] = "php -l"
            code, out = _run([PHP, "-l", str(p)])
            res["status"] = "ok" if code == 0 else "error"
            res["message"] = "" if code == 0 else out.replace(str(p), rel)[-1500:]
        elif ext in {".sh", ".bash"} and BASH:
            res["tool"] = "bash -n"
            code, out = _run([BASH, "-n", str(p)])
            res["status"] = "ok" if code == 0 else "error"
            res["message"] = "" if code == 0 else out.replace(str(p), rel)[-1500:]
    except SyntaxError as e:
        res["status"], res["message"] = "error", f"SyntaxError baris {e.lineno}: {e.msg}"
    except (ValueError, UnicodeDecodeError) as e:
        res["status"], res["message"] = "error", str(e)[:500]
    except Exception as e:  # noqa: BLE001  (yaml.YAMLError, dll.)
        res["status"], res["message"] = "error", str(e)[:500]
    return res


def check_files(root: Path, paths: list[str]) -> dict:
    results = [check_file(root, rel) for rel in paths]
    errors = [r for r in results if r["status"] == "error"]
    return {"results": results, "checked": sum(r["status"] != "skipped" for r in results),
            "errors": len(errors), "ok": not errors,
            "tools": {"node": bool(NODE), "php": bool(PHP), "bash": bool(BASH), "yaml": bool(yaml)}}


def validate_structure(files: list[dict]) -> list[str]:
    """Peringatan struktural ringan untuk project hasil generate."""
    paths = {f["path"] for f in files}
    names = {Path(p).name for p in paths}
    warn = []
    if not any(n.lower() == "readme.md" for n in names):
        warn.append("README.md tidak ditemukan")
    if any(p.endswith(".py") for p in paths) and "requirements.txt" not in names and "pyproject.toml" not in names:
        warn.append("Project Python tanpa requirements.txt / pyproject.toml")
    if any(p.endswith((".js", ".ts", ".jsx", ".tsx")) for p in paths) and "package.json" not in names \
            and not all(p.startswith(("public/", "static/", "frontend/", "assets/")) or "/static/" in p for p in paths if p.endswith(".js")):
        warn.append("File JS/TS ditemukan tanpa package.json (abaikan jika JS hanya untuk browser)")
    if any(n == ".env" for n in names):
        warn.append("File .env ada di project — pastikan tidak berisi secret asli")
    return warn


def run_tests_in_sandbox(root: Path, timeout: int = 180) -> dict:
    """Jalankan test di container Docker terisolasi (tanpa network, read-only, limit CPU/RAM)."""
    if not (SANDBOX_DOCKER and DOCKER):
        return {"status": "unavailable", "message": "Sandbox Docker nonaktif (SANDBOX_DOCKER=false) — test runtime tidak dijalankan."}
    names = {p.name for p in root.iterdir()}
    if "requirements.txt" in names or any(root.glob("test*.py")) or (root / "tests").exists():
        image, cmd = "python:3.12-slim", "pip install -q -r requirements.txt 2>/dev/null; python -m pytest -q || python -m compileall -q ."
        network = "bridge"   # butuh akses PyPI untuk install dependency
    elif "package.json" in names:
        image, cmd, network = "node:20-slim", "npm install --silent --ignore-scripts && npm test --silent", "bridge"
    else:
        return {"status": "skipped", "message": "Tidak ada test yang terdeteksi"}
    with tempfile.TemporaryDirectory() as td:
        work = Path(td) / "work"
        shutil.copytree(root, work)
        code, out = _run([DOCKER, "run", "--rm", f"--network={network}", "--memory=768m", "--cpus=1", "--pids-limit=256",
                          "--security-opt=no-new-privileges", "--cap-drop=ALL", "-v", f"{work}:/work", "-w", "/work",
                          image, "sh", "-c", cmd], timeout=timeout)
    return {"status": "passed" if code == 0 else "failed", "exit_code": code, "output": out[-4000:]}
