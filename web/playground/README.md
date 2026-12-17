# Kasauti judge playground (web page)

A single page where a judge picks a risky config change, edits it, and watches Kasauti
verify it, block it, repair it, sign it and deploy it, or refuse. It calls the real engine
through the playground API (`kasauti/playground/`). All payment traffic is SIMULATED; the
counts the page shows are MEASURED on that traffic.

Plain HTML, CSS and JavaScript: no build step, no frameworks, no CDNs or web fonts.

## Run it locally

From the repository root, with the project installed (`pip install -e ".[dev]" cryptography`):

```sh
python -m kasauti.playground.dev
```

Then open <http://127.0.0.1:8787/playground/>. The dev server binds to 127.0.0.1 only and
serves this page plus the API at `/api/playground/*` on the same origin.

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
   or the refusal. S6 is a scope check and shows an authorized-versus-effect bar instead.

## Pointing it at a hosted API

The API base is resolved in this order:

1. `?api=<url>` on the page URL, e.g. `.../playground/?api=https://abc.lambda-url.eu-west-1.on.aws`
2. `window.KASAUTI_API` set in `config.js`
3. the same origin: `/api/playground`

Requests are sent with credentials, because the API keeps a signed anonymous session cookie for
rate limiting. For a cross-origin deployment, set `KASAUTI_PLAYGROUND_ORIGIN` on the Lambda to the
exact origin that serves this page. The page's Content-Security-Policy allows `connect-src` to any
`https:` origin and to `127.0.0.1` and `localhost`.

## Errors the page handles

| Response | What the judge sees |
| --- | --- |
| invalid JSON in the editor | caught before sending, with line and column |
| 400 | the server's validation message under the editor |
| 429 | "Rate limited, try again in N s" with a countdown; buttons re-enable after it |
| 503 | the kill-switch or daily-cap message |
| network failure | where the page tried to reach the API, and how to start it locally |

## Safety

Server and user values are only ever written with `textContent` and `createElement`; there is no
HTML string building and no evaluation of code. `tests/unit/test_playground_web.py` checks this and
that the dev server serves the page and the presets API.
