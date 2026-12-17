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
