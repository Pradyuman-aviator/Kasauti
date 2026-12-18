# Kasauti judge playground (web page)

A single page where a judge picks a risky config change, edits it, and watches Kasauti
verify it, block it, repair it, sign it and deploy it, or refuse. It calls the real engine
through the playground API (`kasauti/playground/`). All payment traffic is SIMULATED; the
counts the page shows are MEASURED on that traffic.

## Run the dashboard locally

After `bun install` and `bun run setup`, start the simulated API in one terminal from the repository root.

```sh
(cd packages/engine && node scripts/py.mjs -m kasauti.playground.dev)
```

In a second terminal run `bun run --cwd apps/kasauti dev`. Open [Playground](http://localhost:3000/playground/?preset=N1) in the dashboard. Next.js forwards local API calls to port 8787. The exported Lambda site handles them on the same origin.

## What a judge does (under 2 minutes)

1. **Pick a scenario**: Silent approval (N1), Pricing unit slip (N2), Empty cleanup selector (S6),
   Tamper after signing, AllAtOnce rollout. `?preset=N2` in the URL selects one directly.
2. **Edit the candidate config** in the JSON editor. **Diff vs baseline** lists only the changed
   paths, compared with the live baseline the API publishes.
3. **Verify** (Ctrl+Enter). The page shows the verdict (PASS, REVIEW REQUIRED, BLOCKED, INCONCLUSIVE),
   each reason with its count, and for BLOCKED the corrective repair options. **Apply this repair**
   loads the repaired config into the editor.
4. **Sign & deploy**. The server verifies again, signs an attestation for a PASS, and deploys through
   the broker. The page shows the attestation and each stage (verify, attest, broker, Stage 2, deployed)
   or the refusal. S6 is a scope check and shows an authorized and actual effect bar instead.

## Pointing it at a hosted API

The API base is resolved in this order:

1. `?api=<url>` on the page URL, e.g. `.../playground/?api=https://abc.lambda-url.eu-west-1.on.aws`
2. `window.KASAUTI_API` set in `config.js`
3. the same origin: `/api/playground`

Requests are sent with credentials, because the API keeps a signed anonymous session cookie for
rate limiting. For a cross-origin deployment, set `KASAUTI_PLAYGROUND_ORIGIN` on the Lambda to the
exact origin that serves this page. An external API requires confirmation before loading scenarios. The deployed host must also allow that connection in its content security policy. The default Lambda policy restricts connections to the same origin.

Invalid JSON stays in the editor. When the server rate-limits a request, the controls use the retry delay supplied by the API. A deployment test always needs an explicit click.
