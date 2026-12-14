"""本地联调入口。在仓库根目录运行 python -m scripts.preview_frontend。"""

import argparse
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

HOST = "127.0.0.1"
FRONTEND_PORT = 5173
API_PORT = 8000


class PreviewHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        # Native modules load independently. Don't reuse old code after a local edit.
        if not self.path.startswith("/assets/"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()


def serve_with_api(site: ThreadingHTTPServer, origin: str) -> None:
    import uvicorn

    os.environ.setdefault("CORS_ORIGINS", f"{origin},http://localhost:{FRONTEND_PORT}")
    config = uvicorn.Config("api.main:app", host=HOST, port=API_PORT, access_log=False)

    # 先占用两个端口，避免后端端口冲突时留下只能打开首页的预览。
    with config.bind_socket() as api:
        thread = Thread(target=site.serve_forever, daemon=True)
        thread.start()
        try:
            print(f"前端预览 {origin}", flush=True)
            uvicorn.Server(config).run(sockets=[api])
        finally:
            site.shutdown()
            thread.join()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frontend-only", action="store_true", help="只启动静态页面，使用已运行的后端")
    args = parser.parse_args()
    origin = f"http://{HOST}:{FRONTEND_PORT}"
    directory = Path(__file__).resolve().parents[1] / "frontend"
    handler = partial(PreviewHandler, directory=directory)
    with ThreadingHTTPServer((HOST, FRONTEND_PORT), handler) as site:
        if args.frontend_only:
            print(f"前端预览 {origin}", flush=True)
            site.serve_forever()
        else:
            serve_with_api(site, origin)


if __name__ == "__main__":
    main()
