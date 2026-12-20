# Getting started

Requires Python 3.10+ and a POSIX shell (macOS, Linux, or WSL).

From the docs-tooling checkout:

```sh
./docs setup
./docs
```

Open **http://127.0.0.1:8000**. The server reloads Markdown changes. Press **Ctrl+C** to stop.

`./docs` defaults to `./docs serve`. Setup installs this checkout in editable mode into its `.venv`; you do not need to activate that environment. Setup requires package-index access or a configured offline wheelhouse.

## Common commands

```sh
./docs serve                              # Serve the current repository
./docs serve --dev-addr 127.0.0.1:8001     # Choose another port
./docs build                              # Strict build into site/
./docs build --site-dir /tmp/my-docs-site  # Choose an output directory
./docs test                               # Run utility tests
./docs help
```

Existing MkDocs configuration can customize the build destination and documentation directory. CLI arguments override configuration.

## Serve another repository

From a sibling repository, such as x-commerce:

```sh
../docs-tooling/docs
```

The default content root is your **current working directory**, while the Python environment stays in docs-tooling. You can also select the repository explicitly:

```sh
./docs serve --repo-root ../x-commerce
```

Root Markdown and the repository's `docs/` directory are discovered automatically. No MkDocs configuration is required.

## Customize setup

```sh
DOCS_PYTHON=python3.12 ./docs setup
DOCS_VENV=/tmp/my-docs-env ./docs setup
DOCS_VENV=/tmp/my-docs-env ./docs serve
```

Use the same `DOCS_VENV` for setup and subsequent commands. Relative environment paths are relative to your working directory; an absolute path is best when switching repositories.

The shell shortcuts are checkout conveniences. Installed-wheel users and native Windows users can use the `3neti-docs serve` and `3neti-docs build --strict` commands described in [README.md](README.md).
