"""Serve the bundled demo website:  python scripts/serve_demo_site.py  ->  http://127.0.0.1:8765"""
import functools
import http.server
import sys
from pathlib import Path

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
ROOT = Path(__file__).resolve().parents[1] / "demo_site"
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
with http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler) as server:
    print(f"Demo site on http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
    server.serve_forever()
