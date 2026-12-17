"""Upload web/ to the site bucket and invalidate CloudFront.  AWS_PROFILE=<p> python infra/publish_site.py"""

from __future__ import annotations

import mimetypes
import time
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1] / "web"
SKIP = {"node_modules", "dist", ".vite", "src", "__pycache__"}


def outputs(stack: str = "kasauti") -> dict[str, str]:
    outs = boto3.client("cloudformation").describe_stacks(StackName=stack)["Stacks"][0].get("Outputs", [])
    return {o["OutputKey"]: o["OutputValue"] for o in outs}


def main() -> None:
    o = outputs()
    s3 = boto3.client("s3")
    n = 0
    for f in ROOT.rglob("*"):
        if f.is_dir() or any(part in SKIP for part in f.relative_to(ROOT).parts):
            continue
        key = f.relative_to(ROOT).as_posix()
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        s3.upload_file(str(f), o["SiteBucketName"], key, ExtraArgs={"ContentType": ctype})
        n += 1
    boto3.client("cloudfront").create_invalidation(
        DistributionId=o["SiteDistributionId"],
        InvalidationBatch={"Paths": {"Quantity": 1, "Items": ["/*"]}, "CallerReference": str(time.time())})
    print(f"uploaded {n} files; site: {o['SiteUrl']}  playground: {o['SiteUrl']}/playground/")


if __name__ == "__main__":
    main()
