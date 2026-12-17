"""Where things live, in the monorepo and in the Lambda bundle.

Repo layout (docs/monorepo-plan.md):

    apps/kasauti/        the deployed site (Next.js static export to out/); public/ holds
                         playground, verify, data
    apps/web/            earlier Vite dashboard, no longer deployed
    packages/engine/     this package, demo/, bench/, tests/, tools/
    packages/infra/      CloudFormation template and the Lambda build
    docs/                claims, benchmark and AWS evidence

In the Lambda bundle (packages/infra/build.py) kasauti/, demo/ and the built
dashboard (web/) sit side by side, and there is no docs/ or infra/.
"""

from __future__ import annotations

from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]          # packages/engine, or the Lambda code root
REPO = ENGINE.parents[1]                              # only meaningful in a checkout
CONTRACTS = ENGINE / "demo" / "chillar_pay" / "contracts"
DOCS = REPO / "docs"
EVIDENCE = DOCS / "aws-evidence"
WEB_APP = REPO / "apps" / "kasauti"    # the site packages/infra/build.py deploys
INFRA = REPO / "packages" / "infra"
TEMPLATE = INFRA / "template.yaml"


def web_root() -> Path:
    """The static site to serve: the bundled build in Lambda, else the site's export, else its public/."""
    bundled = ENGINE / "web"
    if bundled.is_dir():
        return bundled
    dist = WEB_APP / "out"
    return dist if (dist / "index.html").is_file() else WEB_APP / "public"
