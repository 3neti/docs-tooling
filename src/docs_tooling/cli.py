"""CLI defaults layered over native MkDocs configuration and reload handling."""
import argparse
import io
import logging
from pathlib import Path
import tempfile

import yaml
from mkdocs.commands.build import build
from mkdocs.commands.serve import serve
from mkdocs.config import load_config
from mkdocs.config.defaults import MkDocsConfig
from mkdocs.exceptions import MkDocsException, ConfigurationError
from mkdocs.utils import yaml_load
from mkdocs.utils.yaml import get_yaml_loader


class ConfigurationStream:
    """Re-readable MkDocs input, named after the real config for path resolution.

    MkDocs seeks and closes its input on every rebuild. This adapter regenerates
    an inheritance overlay on seek. The original YAML remains an inherited
    source; CLI defaults and plugin options are recomputed on every load.
    """

    def __init__(self, path, root, empty_docs, docs_dir=None, site_dir=None):
        self.name = str(path)
        self.root = root
        self.empty_docs = empty_docs
        self.docs_dir = docs_dir
        self.site_dir = site_dir

    def seek(self, offset):
        if offset != 0:
            raise OSError("Only rewind is supported")
        path = Path(self.name)
        config = {}
        overlay = {}
        if path.is_file():
            context = MkDocsConfig(config_file_path=self.name)
            with path.open(encoding="utf-8") as stream:
                config = yaml_load(stream, get_yaml_loader(config=context))
            if not isinstance(config, dict):
                raise ConfigurationError("Configuration must be a mapping")
            overlay["INHERIT"] = self.name
        else:
            overlay["site_name"] = self.root.name
        if "theme" not in config:
            overlay["theme"] = {"name": "material"}
        plugins = config.get("plugins", ["docs-tooling", "search", "awesome-nav"])
        if isinstance(plugins, dict):
            plugins["docs-tooling"] = {**(plugins.get("docs-tooling") or {}), "repo_root": str(self.root)}
        elif isinstance(plugins, list):
            for index, plugin in enumerate(plugins):
                if plugin == "docs-tooling" or isinstance(plugin, dict) and "docs-tooling" in plugin:
                    options = plugin.get("docs-tooling") if isinstance(plugin, dict) else {}
                    plugins[index] = {"docs-tooling": {**(options or {}), "repo_root": str(self.root)}}
                    break
            else:
                plugins.insert(0, {"docs-tooling": {"repo_root": str(self.root)}})
        else:
            raise ConfigurationError("plugins must be a list or mapping")
        overlay["plugins"] = plugins
        if self.docs_dir is not None:
            overlay["docs_dir"] = str((self.root / self.docs_dir).resolve())
        elif "docs_dir" not in config and not (path.parent / "docs").is_dir():
            overlay["docs_dir"] = str(self.empty_docs)
        if self.site_dir is not None:
            overlay["site_dir"] = str((self.root / self.site_dir).resolve())
        self.stream = io.StringIO(yaml.dump(overlay, sort_keys=False))
        return 0

    def read(self, size=-1):
        return self.stream.read(size)

    def close(self):
        # MkDocs owns each read cycle; the adapter lives for the whole command.
        pass


def main():
    parser = argparse.ArgumentParser(prog="3neti-docs")
    parser.add_argument("command", choices=("serve", "build"))
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--docs-dir", type=Path)
    parser.add_argument("--config-file", type=Path)
    parser.add_argument("--dev-addr", default="127.0.0.1:8000")
    parser.add_argument("--site-dir", type=Path)
    parser.add_argument("--strict", action="store_true", default=None)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s - %(message)s")
    root = args.repo_root.resolve()
    if not root.is_dir():
        parser.error(f"Repository directory does not exist: {root}")
    config_path = root / (args.config_file or "mkdocs.yml")
    if not args.config_file and not config_path.exists() and (root / "mkdocs.yaml").is_file():
        config_path = root / "mkdocs.yaml"
    if args.config_file and not config_path.is_file():
        parser.error(f"Configuration does not exist: {config_path}")
    with tempfile.TemporaryDirectory(prefix="3neti-docs-") as temporary:
        empty_docs = Path(temporary) / "docs"
        empty_docs.mkdir()
        source = ConfigurationStream(config_path, root, empty_docs, args.docs_dir, args.site_dir)
        try:
            if args.command == "serve":
                serve(config_file=source, strict=args.strict, dev_addr=args.dev_addr)
            else:
                config = load_config(source, strict=args.strict)
                config.plugins.on_startup(command="build", dirty=False)
                try:
                    build(config)
                finally:
                    config.plugins.on_shutdown()
        except MkDocsException as error:
            parser.exit(1, f"{error}\n")
