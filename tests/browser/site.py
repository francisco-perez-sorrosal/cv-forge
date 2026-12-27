"""The page as a visitor gets it: rendered to disk and served over HTTP.

It is written twice. `full/` holds the page beside a copy of the site's static
files, as published. `bare/` holds the page alone, as the MCP server returns it.
"""

from __future__ import annotations

import shutil
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cv_forge.render.renderers import render_html
from tests.support.html_page_data import long_showcase_store

STATIC_FILES = Path(__file__).parents[2] / "deploy" / "site" / "static"
# A calendar tag, so the page shows what only a published release shows.
RELEASE_TAG = "2026.12.1"
# Another page, for showing the CV inside a frame.
HOST_PAGE = """<!doctype html><title>Host</title>
<iframe style="width:100vw;height:100vh;border:0"></iframe>
"""


@dataclass(frozen=True)
class Site:
    """Where the two copies of the page are served from."""

    origin: str

    def address(
        self, look: str | None, *, assets: bool, query: str = "", at: str = ""
    ) -> str:
        """The page's address: `look` pins a theme, `at` names an entry."""
        parameters = "&".join(
            part for part in (f"theme={look}" if look else "", query) if part
        )
        return "".join(
            (
                f"{self.origin}/{'full' if assets else 'bare'}/",
                f"?{parameters}" if parameters else "",
                f"#{at}" if at else "",
            )
        )


class _UncachedHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        # A browser's heuristic cache would otherwise serve an older build.
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args: object) -> None:
        """Requests are asserted on in the browser, not read from a log."""


def write_site(root: Path) -> None:
    page = render_html(long_showcase_store(), release_tag=RELEASE_TAG)
    for copy in ("full", "bare"):
        (root / copy).mkdir()
        (root / copy / "index.html").write_text(page, encoding="utf-8")
    shutil.copytree(STATIC_FILES, root / "full", dirs_exist_ok=True)
    (root / "full" / "host.html").write_text(HOST_PAGE, encoding="utf-8")


@contextmanager
def served(root: Path) -> Iterator[Site]:
    handler = partial(_UncachedHandler, directory=str(root))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield Site(f"http://127.0.0.1:{server.server_port}")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
