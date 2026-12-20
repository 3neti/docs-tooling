# 3neti docs-tooling

A language-independent Python utility for serving and building repository Markdown with MkDocs. It provides a Material theme, search, automatic navigation, Mermaid diagrams, root Markdown discovery, and repository-relative links. It does not require PHP, Laravel, or Node.

## Install and run

For checkout-based shell shortcuts, see [Getting started](GETTING_STARTED.md):

```sh
./docs setup
./docs         # Serve the current repository at http://127.0.0.1:8000
./docs build   # Strict build into site/
./docs test
```


Requires Python 3.10 or newer. From a consuming repository with docs-tooling checked out beside it:

```sh
python3.12 -m venv .venv-docs
.venv-docs/bin/python -m pip install -e ../docs-tooling
.venv-docs/bin/3neti-docs serve
.venv-docs/bin/3neti-docs build --strict
```

The default server is http://127.0.0.1:8000. The default build destination is `site/`.

Both commands accept `--repo-root`, `--docs-dir`, `--config-file`, `--site-dir`, and `--strict`. Serve also uses `--dev-addr`. CLI path arguments are resolved from the repository. Paths inside configuration (including `docs_dir`, `site_dir`, `theme.custom_dir`, `hooks`, and `watch`) are resolved by MkDocs from the configuration directory. The CLI discovers `mkdocs.yml`, then `mkdocs.yaml`. Native MkDocs inheritance (`INHERIT`), `!ENV`, and extension callable tags are supported. Configuration is trusted executable input, just as with ordinary MkDocs.

No configuration is required. A repository can customize the site using `mkdocs.yml`:

```yaml
site_name: My Project
theme:
  name: material
plugins:
  - docs-tooling
  - search
  - awesome-nav
```

This configuration also supports ordinary `mkdocs serve` and `mkdocs build`. A root-only repository should use the CLI; it supplies a temporary empty documentation directory. Use `include_root: false` under the plugin configuration to disable root discovery. `repo_root` overrides the plugin's default repository location (the configuration directory). Explicit custom themes and Markdown-extension options take precedence over shared defaults. Material presentation defaults apply only to Material; an explicit `mkdocs` or other theme is preserved. A relative plugin `repo_root` is resolved from the configuration directory.

## Discovery and links

The `docs/` tree retains its URLs and `.nav.yml` ordering. Root `*.md` files appear in a Repository section at `repository/`. A root README becomes the homepage only when the docs tree has no homepage. When `index.md` and `README.md` coexist in a documentation directory, index wins and README links resolve to index.

For curated navigation without a wildcard, add `Repository: repository` to the root `.nav.yml`. Otherwise automatic navigation includes it. Root filenames remain case-sensitive on case-sensitive filesystems. Root pages that produce the same output URL (for example `index.md` and `README.md` when docs already has a homepage) fail instead of overwriting one another.

`repository/`, `_repository_assets/`, and `_docs_tooling/` are reserved output namespaces. Conflicting documentation paths fail with a clear error. Markdown links and images are resolved against original source files; referenced local non-Markdown files are copied to `_repository_assets/`. Inline and reference-style Markdown links are supported. Raw HTML URLs and links inside JavaScript/CSS are not rewritten.

Hidden files, dependency directories (`vendor`, `node_modules`), and build directories (`site`, `dist`, `build`, `__pycache__`) are excluded. References into excluded paths or outside the repository, including escaping symlinks, fail. Directory symlinks in the docs tree are rejected to prevent traversal cycles. Only `.nav.yml` outside excluded directories is retained as hidden navigation metadata; symlinked navigation metadata is rejected. This is a documentation publishing utility: review referenced files before publishing a site.

Markdown changes under docs and root Markdown additions, updates, and removals trigger live reload. The CLI uses a re-readable in-memory configuration overlay with the original configuration filename, so editing the main configuration reloads its values on rebuild. Restart serving after changing watched directories, creating a previously absent docs tree, or changing the bind address. Inherited configuration files and referenced assets outside docs need explicit `watch` entries to trigger rebuilds. Mermaid currently loads the same pinned CDN runtime used by x-commerce and requires network access in the browser.

## Develop and test

Run from this checkout; no consumer installation is required:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/3neti-docs build --strict
.venv/bin/python -m pip wheel --no-deps . --wheel-dir dist
.venv/bin/python scripts/verify-wheel.py dist/3neti_docs_tooling-0.1.0-py3-none-any.whl
```

On Windows, use `.venv\Scripts\python.exe` and `.venv\Scripts\3neti-docs.exe`. The wheel verifier creates a fresh environment, installs the wheel and dependencies, checks package resources and dependency consistency, and runs copied tests outside the checkout. For offline verification, set `PIP_NO_INDEX=1` and `PIP_FIND_LINKS` to a complete wheelhouse. The localhost live-reload test reports a skip when sandbox permissions forbid binding a socket; the in-process serving/rebuild regression still runs.

For release artifacts, install `build` and `twine` in the development environment, run `python -m build` to create both sdist and wheel, then `python -m twine check dist/*`. Dependency ranges are compatibility constraints, not a reproducible dependency lock; capture the tested resolution with `python -m pip freeze` in release validation records.

The consuming x-commerce repository supplies Pest integration checks and npm-driven Playwright tests. They are development tooling, not runtime requirements of this Python package.

## Distribution

Install a released wheel from [GitHub Releases](https://github.com/3neti/docs-tooling/releases). For a hosted documentation build, pin the release URL and its SHA-256 hash in the consumer's requirements file.

```sh
python -m pip install 'https://github.com/3neti/docs-tooling/releases/download/v0.1.0/3neti_docs_tooling-0.1.0-py3-none-any.whl'
```

The package is distributed under the [MIT license](LICENSE).

Known boundaries: raw HTML and CSS/JavaScript URLs are not rewritten; Mermaid uses a pinned CDN runtime; arbitrary third-party plugin compatibility is not guaranteed. The package contains no commercial content or finance calculations.
