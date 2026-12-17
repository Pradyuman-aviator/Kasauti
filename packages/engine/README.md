# Kasauti engine

The Python package behind Kasauti: replay, contracts, repair, attestations, the broker and the AWS
handlers, plus the Chillar Pay demo service (`demo/`), the benchmark (`bench/`) and the tests.

From the repository root, `bun run setup` creates `.venv` here and installs the package with its
`dev` and `aws` extras; `bun run test --filter=@kasauti/engine` runs ruff and pytest. See the root
README for the full picture.
