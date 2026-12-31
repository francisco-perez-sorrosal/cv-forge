"""Entrypoint of the MCP server on Wasmer Edge, where Anybuild serves `app`.

The image holds this repository as it is, with nothing installed, so `src/` is
put on the path here. `app` is made on import so that data that cannot be read
stops the start and not the first request. Making it reads local files only;
the first release is fetched once the app has started.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from cv_forge.data.bootstrap import build_provider_from_env  # noqa: E402
from cv_forge.mcp.app import create_app, serve_http  # noqa: E402

app = create_app(build_provider_from_env())

if __name__ == "__main__":
    serve_http(app)
