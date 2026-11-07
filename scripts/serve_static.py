"""Serve dist/demo on 127.0.0.1 to check the static demo before publishing it."""
import functools
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "dist" / "demo"
port = int(sys.argv[1]) if len(sys.argv) > 1 else 8770
handler = functools.partial(SimpleHTTPRequestHandler, directory=str(DIR))
print(f"static demo on http://127.0.0.1:{port}", flush=True)
ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()
