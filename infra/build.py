"""Build the Lambda code bundle and the dependency layer (no SAM CLI or Docker needed).

    python infra/build.py

Creates build/lambda (kasauti + demo packages and contracts) and
build/layer/python (pyyaml, cryptography) using manylinux wheels for the
python3.12 x86_64 Lambda runtime. Then deploy with:

    aws cloudformation package --template-file infra/template.yaml \
        --s3-bucket <artifacts-bucket> --output-template-file build/packaged.yaml
    aws cloudformation deploy --template-file build/packaged.yaml --stack-name kasauti \
        --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND --region ap-south-1
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"


def main() -> None:
    code, layer = BUILD / "lambda", BUILD / "layer" / "python"
    shutil.rmtree(BUILD, ignore_errors=True)
    code.mkdir(parents=True)
    layer.mkdir(parents=True)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "tests")
    for pkg in ("kasauti", "demo"):
        shutil.copytree(ROOT / pkg, code / pkg, ignore=ignore)
    # the public site Lambda serves web/ (static files only, no node tooling)
    shutil.copytree(ROOT / "web", code / "web",
                    ignore=shutil.ignore_patterns("node_modules", "dist", ".vite", "src", "*.ts", "*.tsx",
                                                  "package*.json", "bun.lock", "tsconfig*.json"))
    subprocess.check_call([
        sys.executable, "-m", "pip", "install", "--quiet", "--target", str(layer),
        "--platform", "manylinux2014_x86_64", "--implementation", "cp", "--python-version", "3.12",
        "--only-binary=:all:", "pyyaml>=6", "cryptography>=42", "anthropic[bedrock]>=2.20",
    ])
    print(f"built {code} and {layer}")


if __name__ == "__main__":
    main()
