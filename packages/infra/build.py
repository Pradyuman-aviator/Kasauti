"""Build the Lambda code bundle and the dependency layer (no SAM CLI or Docker needed).

    bun run build            # from the repo root: builds the dashboard first, then this

Creates packages/infra/build/lambda (kasauti + demo packages and contracts,
plus the built dashboard as web/) and build/layer/python (pyyaml,
cryptography, anthropic) using manylinux wheels for the python3.12 x86_64
Lambda runtime. `bun run deploy` then packages and deploys the template.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

INFRA = Path(__file__).resolve().parent
REPO = INFRA.parents[1]
ENGINE = REPO / "packages" / "engine"
WEB_DIST = REPO / "apps" / "kasauti" / "out"
BUILD = INFRA / "build"


def main() -> None:
    web_dist = REPO / os.environ.get("KASAUTI_SITE_DIST", str(WEB_DIST))
    code, layer = BUILD / "lambda", BUILD / "layer" / "python"
    shutil.rmtree(BUILD, ignore_errors=True)
    code.mkdir(parents=True)
    layer.mkdir(parents=True)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "tests")
    if not (web_dist / "index.html").is_file():
        sys.exit(f"{web_dist} is missing: build the dashboard first (bun run build from the repo root)")
    for pkg in ("kasauti", "demo"):
        shutil.copytree(ENGINE / pkg, code / pkg, ignore=ignore)
    # the public site Lambda serves the built dashboard (playground, verify and data come from public/)
    shutil.copytree(web_dist, code / "web", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    subprocess.check_call([
        sys.executable, "-m", "pip", "install", "--quiet", "--target", str(layer),
        "--platform", "manylinux2014_x86_64", "--implementation", "cp", "--python-version", "3.12",
        "--only-binary=:all:", "pyyaml>=6", "cryptography>=42", "anthropic[bedrock]>=2.20",
    ])
    print(f"built {code} and {layer}")


if __name__ == "__main__":
    main()
