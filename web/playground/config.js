// Where the playground API lives. Leave empty to use the same origin ("/api/playground",
// which is what `python -m kasauti.playground.dev` serves). For a hosted Lambda Function URL,
// set it to that URL, e.g. "https://abc123.lambda-url.eu-west-1.on.aws".
// A `?api=<url>` query parameter on the page overrides this value.
window.KASAUTI_API = window.KASAUTI_API || "";
