#!/usr/bin/env node
// Package and deploy the Kasauti CloudFormation stack from packages/infra/build (run `bun run build` first;
// `bun run deploy` does that for you through turbo).
//
// Required:  KASAUTI_ARTIFACTS_BUCKET  S3 bucket for packaged Lambda code
// Optional:  AWS_PROFILE, AWS_REGION (default ap-south-1), KASAUTI_STACK (default kasauti),
//            KASAUTI_PARAMS ("Key=Value Key2=Value2" parameter overrides), AWS_CLI (path to aws)
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const INFRA = join(dirname(fileURLToPath(import.meta.url)), "..");
const env = process.env;
const bucket = env.KASAUTI_ARTIFACTS_BUCKET;
if (!bucket) {
  console.error("Set KASAUTI_ARTIFACTS_BUCKET to the S3 bucket that holds packaged Lambda code.");
  process.exit(1);
}
if (!existsSync(join(INFRA, "build", "lambda"))) {
  console.error("packages/infra/build/lambda is missing: run `bun run build` first.");
  process.exit(1);
}
const localCli = join(INFRA, ".venv", "bin", "aws");
const aws = env.AWS_CLI || (existsSync(localCli) ? localCli : "aws");
const region = env.AWS_REGION || env.AWS_DEFAULT_REGION || "ap-south-1";
const stack = env.KASAUTI_STACK || "kasauti";
const params = (env.KASAUTI_PARAMS || "").split(/\s+/).filter(Boolean);

function aws_(args) {
  // Parameter overrides can include PlaygroundSecret. Keep values out of Turbo logs.
  console.log(`$ aws ${args[0]} ${args[1]} --region ${region}`);
  const r = spawnSync(aws, [...args, "--region", region], { cwd: INFRA, stdio: "inherit" });
  if (r.error || r.status !== 0) {
    console.error(r.error ? `cannot run ${aws}: ${r.error.message} (set AWS_CLI)` : `aws exited ${r.status}`);
    process.exit(r.status || 1);
  }
}

aws_(["cloudformation", "package", "--template-file", "template.yaml", "--s3-bucket", bucket,
      "--output-template-file", join("build", "packaged.yaml")]);
aws_(["cloudformation", "deploy", "--template-file", join("build", "packaged.yaml"), "--stack-name", stack,
      "--capabilities", "CAPABILITY_IAM", "CAPABILITY_AUTO_EXPAND", "--no-fail-on-empty-changeset",
      ...(params.length ? ["--parameter-overrides", ...params] : [])]);
console.log(`deployed stack ${stack} in ${region}`);
