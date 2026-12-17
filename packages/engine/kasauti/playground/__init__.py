"""Judge playground backend: isolated app, rate limiting, budgets.

Design doc: §13.1. Issues: #30. Owner: Pradyuman (C/D).

- `service.handle`: presets, verify, deploy, scope on the real local engine (SIMULATED payments).
- `limits`: per-session token bucket, global daily cap, kill switch; memory and DynamoDB stores.
- `handler.lambda_handler`: Lambda Function URL entry point (signed session cookie, CORS).
- `python -m kasauti.playground.dev`: localhost server for the dashboard and the API.
"""
