# demo/

Chillar Pay demo service (SIMULATED), generator, traffic, contracts, scenarios S1-S11 and N1-N26.

- Design doc: §6.1, §14.1
- Issues: #4, #19, #34
- Owner: both

Generate the simulated candidate config and a repeatable stream of scoring
events locally.

```sh
python -m demo.chillar_pay config --version 43 > risk-features-v43.json
python -m demo.chillar_pay traffic --count 20 --seed 42 > traffic.jsonl
```

With the `aws` extra installed and the demo AWS resources provisioned, create
the hosted candidate version and send synthetic traffic to the scoring Lambda's
`live` alias. The traffic summary reports actual invocation counts by the
Lambda version that ran. Publishing creates a version. AppConfig deployment
is a separate operation.

```sh
python -m demo.chillar_pay publish-v43 --application-id APP_ID --profile-id PROFILE_ID
python -m demo.chillar_pay traffic --count 20 --seed 42 --function SCORE_FUNCTION
```

For issue #4 routing acceptance, add `--verify-routing` and choose a request
count appropriate for the alias weights. The command reads the alias with
`lambda:GetAlias` before sending traffic and exits unsuccessfully if the
observed versions do not match its configured versions.

The optional scoring Lambda reads only the staging `risk-features` profile.
To create it, supply `ScoringAgentLayerArn` for the deployment region and a
`ScoringRevision`. Once staging serves the baseline config, record the
`ScoringPublishedVersion` stack output. For the second deployment, change
`ScoringRevision` and pass the recorded version as `PreviousScoringVersion`.
The stack keeps the previous version and splits `live` traffic evenly between
the two. Use `ScoringFunctionName` as the CLI `--function` value.

## Issue #4 acceptance on AWS

Use the staging stack described above. Supply the **hosted version number**
returned by `publish-v43` or an existing generator upload. AppConfig assigns
that number independently of the simulated v43 label. Leave staging on the
baseline. The check reads the uploaded candidate separately and invokes the
staging scorer with simulated payments. It never deploys or writes configuration.

From `packages/engine` with a configured AWS profile and region, run:

```sh
node scripts/py.mjs -m demo.chillar_pay check-aws \
  --stack "$KASAUTI_STACK" --hosted-version "$HOSTED_VERSION" \
  --count 20 --seed 42 > chillar-pay-routing.json
```

Required permissions are `cloudformation:DescribeStacks`,
`appconfig:GetHostedConfigurationVersion`, `lambda:GetAlias` and
`lambda:InvokeFunction` on the relevant resources. Invocations can incur charges.

Only attach the JSON to the issue after a successful exit and a `PASS` result.
The report includes the hosted content hash, measured edit count versus the
simulated baseline, configured versions, and observed counts by version.
Every response must contain a scoring decision. Both versions must execute.
A small sample can miss a low-weight version. Inspect the alias and rerun with
a larger count if needed. The report excludes raw payment events.
