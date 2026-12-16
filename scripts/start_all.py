"""One-command launcher for all four local services.

Run from the repo root:  python -m scripts.start_all
Or double-click:         start-all.cmd

Services:
  1. main backend   http://127.0.0.1:8000  (uvicorn api.main:app --reload)
  2. main frontend  http://127.0.0.1:5173  (scripts.preview_frontend --frontend-only)
  3. admin backend  http://127.0.0.1:8100  (admin-console/backend/run.py)
  4. admin frontend http://127.0.0.1:5174  (vite dev)

Press Ctrl+C in this window to stop all four together (no orphan processes).
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
CREATE_NEW_CONSOLE = 0x00000010 if os.name == "nt" else 0

def _npm() -> str:
    return "npm.cmd" if os.name == "nt" else "npm"


def build_services() -> list[tuple[str, int, list[str], Path, str]]:
    npm_cache = Path(os.environ.get("USERPROFILE", str(Path.home()))) / ".npm-cache"
    npm_cache.mkdir(parents=True, exist_ok=True)
    frontend = ROOT / "admin-console" / "frontend"
    return [
        ("main-backend", 8000,
         [PY, "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload"],
         ROOT, "/api/v1/health"),
        ("main-frontend", 5173,
         [PY, "-m", "scripts.preview_frontend", "--frontend-only"],
         ROOT, "/"),
        ("admin-backend", 8100,
         [PY, "run.py"],
         ROOT / "admin-console" / "backend", "/"),
        ("admin-frontend", 5174,
         [_npm(), "run", "dev"],
         frontend, "/"),
    ]


def port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def ready(port: int, path: str) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=2):
            return True
    except Exception:
        return False


def stop_all(procs: list[tuple[str, subprocess.Popen]]) -> None:
    for name, p in procs:
        if p.poll() is None:
            print(f"[stop] {name}", flush=True)
            p.terminate()
    for _, p in procs:
        try:
            p.wait(timeout=6)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(timeout=3)


def main() -> int:
    procs: list[tuple[str, subprocess.Popen]] = []
    services = build_services()

    for name, port, argv, cwd, _ in services:
        if port_open(port):
            print(f"[skip] {name}: port {port} already in use", flush=True)
            continue
        env = os.environ.copy()
        env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
        home = Path(env.get("USERPROFILE", str(Path.home())))
        env["TMP"] = env["TEMP"] = str(home / "AppData" / "Local" / "Temp")
        # Keep npm\'s cache/update-notifier in the user profile, never in the repo.
        env["npm_config_cache"] = str(home / ".npm-cache")
        env["NO_UPDATE_NOTIFIER"] = "1"
        p = subprocess.Popen(
            argv, cwd=str(cwd), env=env,
            creationflags=CREATE_NEW_CONSOLE,
        )
        procs.append((name, p))
        print(f"[start] {name} (pid={p.pid})", flush=True)

    print("\nWaiting for services to become ready...", flush=True)
    deadline = time.time() + 120
    pending = {name: (port, path) for name, port, _, _, path in services}
    while pending and time.time() < deadline:
        for name in list(pending):
            port, path = pending[name]
            if ready(port, path):
                print(f"[ready] http://127.0.0.1:{port}", flush=True)
                del pending[name]
        if pending:
            time.sleep(1)
    for name, (port, _) in pending.items():
        print(f"[timeout] {name} on port {port} did not become ready", flush=True)

    print("\nAll services:")
    for name, port, _, _, _ in services:
        print(f"  {name:16} http://127.0.0.1:{port}", flush=True)
    print("\nPress Ctrl+C to stop all four services.", flush=True)

    try:
        while True:
            time.sleep(1)
            for name, p in procs:
                if p.poll() is not None:
                    print(f"[exited] {name} (code {p.returncode})", flush=True)
                    procs = [(n, q) for n, q in procs if n != name]
    except KeyboardInterrupt:
        pass
    finally:
        stop_all(procs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
