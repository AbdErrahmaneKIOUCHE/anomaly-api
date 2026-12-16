"""Build the static site published to GitHub Pages.

    python scripts/build_site.py --out site --coverage htmlcov --commit <sha>

Produces:
    site/index.html       landing page with build information
    site/openapi.json     the API contract, exported from the code
    site/api.html         interactive API reference rendered from openapi.json
    site/coverage/        the HTML coverage report of the test run
"""

from __future__ import annotations

import argparse
import html
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

from anomaly_api.main import APP_VERSION, app

REDOC = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Anomaly API reference</title>
<meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body><redoc spec-url="openapi.json"></redoc>
<script src="https://cdn.redoc.ly/redoc/v2.5.0/bundles/redoc.standalone.js"></script>
</body></html>
"""

INDEX = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Anomaly API</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  body {{ font: 16px/1.6 system-ui, sans-serif; max-width: 46rem; margin: 3rem auto;
         padding: 0 1rem; color: #1f2328; }}
  code {{ background: #f6f8fa; padding: .1rem .35rem; border-radius: 4px; }}
  a {{ color: #0969da; }}
  table {{ border-collapse: collapse; }}
  td {{ padding: .2rem 1rem .2rem 0; vertical-align: top; }}
</style></head>
<body>
  <h1>Anomaly API</h1>
  <p>Published automatically by the CI/CD pipeline on every green commit to
     <code>main</code>.</p>
  <table>
    <tr><td>Version</td><td><code>{version}</code></td></tr>
    <tr><td>Commit</td><td><a href="{repo}/commit/{commit}"><code>{short}</code></a></td></tr>
    <tr><td>Built</td><td>{built}</td></tr>
    <tr><td>Image</td><td><code>{image}</code></td></tr>
  </table>
  <ul>
    <li><a href="api.html">API reference</a> (<a href="openapi.json">openapi.json</a>)</li>
    <li><a href="coverage/index.html">Test coverage report</a></li>
    <li><a href="{repo}/actions">Pipeline runs</a></li>
  </ul>
</body></html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("site"))
    parser.add_argument("--coverage", type=Path, default=Path("htmlcov"))
    parser.add_argument("--commit", default="unknown")
    parser.add_argument("--repo", default="https://github.com")
    parser.add_argument("--image", default="anomaly-api")
    args = parser.parse_args()

    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    (out / "openapi.json").write_text(json.dumps(app.openapi(), indent=2))
    (out / "api.html").write_text(REDOC)
    if args.coverage.is_dir():
        shutil.copytree(args.coverage, out / "coverage", dirs_exist_ok=True)
    (out / "index.html").write_text(
        INDEX.format(
            version=html.escape(APP_VERSION),
            commit=html.escape(args.commit),
            short=html.escape(args.commit[:7]),
            repo=html.escape(args.repo),
            image=html.escape(args.image),
            built=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        )
    )
    print(f"Site written to {out}/")


if __name__ == "__main__":
    main()
