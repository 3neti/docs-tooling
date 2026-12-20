"""Shared presentation and safe repository-document discovery."""
from importlib.resources import files as resources
from pathlib import Path
import posixpath
import os
from urllib.parse import quote, unquote, urlsplit, urlunsplit

from markdown.extensions import Extension
from markdown.treeprocessors import Treeprocessor
from mkdocs.config import Config, config_options
from mkdocs.exceptions import PluginError
from mkdocs.plugins import BasePlugin
from mkdocs.structure.files import File, InclusionLevel
from mkdocs.utils import yaml_load
from mkdocs.utils.yaml import get_yaml_loader
import yaml
from pathspec import GitIgnoreSpec

EXCLUDED = {"vendor", "node_modules", "site", "dist", "build", "__pycache__"}
RESERVED = {"repository", "_repository_assets", "_docs_tooling"}


class LinkProcessor(Treeprocessor):
    def __init__(self, md, plugin):
        super().__init__(md)
        self.plugin = plugin

    def run(self, root):
        for element in root.iter():
            for attribute in ("href", "src"):
                if attribute in element.attrib:
                    element.set(attribute, self.plugin.resolve_link(element.get(attribute)))


class RepositoryLinks(Extension):
    def __init__(self, plugin):
        self.plugin = plugin
        super().__init__()

    def extendMarkdown(self, md):
        # Before MkDocs' relative-path processing, after Markdown inline parsing.
        md.treeprocessors.register(LinkProcessor(md, self.plugin), "repository_links", 5)


class ToolingConfig(Config):
    repo_root = config_options.Type(str, default="")
    include_root = config_options.Type(bool, default=True)


class DocsToolingPlugin(BasePlugin[ToolingConfig]):
    def on_config(self, config):
        base = Path(config.config_file_path).parent
        self.root = (base / self.config.repo_root).resolve() if self.config.repo_root else base.resolve()
        self.docs = Path(config.docs_dir).resolve()
        self.site = Path(config.site_dir).resolve()
        # Check directory links before MkDocs follows them during discovery.
        # Directory symlinks can cycle or expose a tree outside the repository.
        for current, directories, filenames in os.walk(self.docs, followlinks=False):
            for name in directories:
                directory = Path(current) / name
                if directory.is_symlink():
                    raise PluginError(f"Symlinked documentation directories are unsupported: {directory}")
        self.aliases = {}
        collisions = []
        for index in self.docs.rglob("index.md"):
            readme = index.with_name("README.md")
            if readme.is_file():
                self.aliases[readme.resolve()] = index.relative_to(self.docs).as_posix()
                collisions.append("/" + readme.relative_to(self.docs).as_posix())
        if collisions:
            extra = GitIgnoreSpec.from_lines(collisions)
            config.exclude_docs = config.exclude_docs + extra if config.exclude_docs else extra
        defaults = yaml.load(resources("docs_tooling").joinpath("defaults.yml").read_text(), Loader=yaml.UnsafeLoader)
        # Keep the validated Theme (custom directories, locale and templates).
        # Never change its name after search plugin selection has occurred.
        if config.theme.name == "material":
            override = {}
            if Path(config.config_file_path).is_file():
                with open(config.config_file_path, encoding="utf-8") as stream:
                    override = yaml_load(stream, get_yaml_loader(config=config)).get("theme", {})
            if not isinstance(override, dict):
                override = {}
            for key, value in defaults["theme"].items():
                if key != "name" and key not in override:
                    config.theme[key] = value
        for extension in defaults["markdown_extensions"]:
            name = extension if isinstance(extension, str) else next(iter(extension))
            if name not in config.markdown_extensions:
                config.markdown_extensions.append(name)
            if isinstance(extension, dict):
                config.mdx_configs.setdefault(name, extension[name])
        config.markdown_extensions.append(RepositoryLinks(self))
        for script in defaults["extra_javascript"]:
            if script not in config.extra_javascript:
                config.extra_javascript.append(script)
        return config

    def safe_path(self, path):
        lexical = Path(os.path.abspath(path))
        resolved = lexical.resolve()
        for candidate in (lexical, resolved):
            try:
                relative = candidate.relative_to(self.root)
            except ValueError:
                raise PluginError(f"Documentation reference escapes repository: {path}")
            if any(part.startswith(".") or part in EXCLUDED for part in relative.parts):
                raise PluginError(f"Documentation reference uses an excluded path: {path}")
        if resolved == self.site or self.site in resolved.parents:
            raise PluginError(f"Documentation reference uses build output: {path}")
        return resolved

    def on_files(self, files, config):
        self.files, self.build_config = files, config
        self.sources = {}
        self.destinations = dict(self.aliases)
        for file in list(files):
            if file.src_uri.split("/")[0] in RESERVED:
                raise PluginError(f"Reserved documentation path: {file.src_uri}")
            if file.abs_src_path and Path(file.abs_src_path).is_relative_to(self.docs):
                # .nav.yml is trusted navigation metadata, not publishable content.
                relative = Path(file.src_uri)
                if any(p.startswith(".") or p in EXCLUDED for p in relative.parts):
                    if relative.name != ".nav.yml" or any(
                        p.startswith(".") or p in EXCLUDED for p in relative.parts[:-1]
                    ):
                        files.remove(file)
                    elif Path(file.abs_src_path).is_symlink():
                        raise PluginError(f"Symlinked navigation metadata is unsupported: {file.src_uri}")
                    continue
                source = self.safe_path(Path(file.abs_src_path))
                self.sources[file.src_uri] = source
                self.destinations[source] = file.src_uri
        if self.config.include_root:
            for source in sorted(self.root.glob("*.md")):
                if source.name.startswith("."):
                    continue
                self.safe_path(source)
                destination = f"repository/{source.name}"
                if source.name.lower() == "readme.md" and not any(
                    files.get_file_from_path(name) for name in ("index.md", "README.md")
                ):
                    destination = "index.md"
                generated = File.generated(config, destination, abs_src_path=str(source))
                if any(existing.dest_uri == generated.dest_uri for existing in files):
                    raise PluginError(f"Conflicting documentation URL: {destination}")
                files.append(generated)
                self.sources[destination] = source
                self.destinations[source.resolve()] = destination
        # Excluded docs/README is an alias to docs/index, avoiding duplicate URLs.
        readme = files.get_file_from_path("README.md")
        if readme and files.get_file_from_path("index.md") and (self.docs / "index.md").is_file():
            self.destinations[(self.docs / "README.md").resolve()] = "index.md"
            files.remove(readme)
        files.append(File.generated(config, "repository/.nav.yml", content="title: Repository\nnav:\n  - '*'\n"))
        for asset in resources("docs_tooling").joinpath("assets").iterdir():
            files.append(File.generated(config, f"_docs_tooling/{asset.name}", content=asset.read_bytes()))
        return files

    def on_page_markdown(self, markdown, page, config, files):
        self.page = page
        return markdown

    def resolve_link(self, value):
        url = urlsplit(value)
        if url.scheme or url.netloc or not url.path or url.path.startswith("/"):
            return value
        source = self.sources.get(self.page.file.src_uri)
        if source is None:
            return value
        candidate = self.safe_path(source.parent / unquote(url.path))
        destination = self.destinations.get(candidate)
        if destination is None and candidate.is_dir():
            for name in ("index.md", "README.md"):
                destination = self.destinations.get((candidate / name).resolve())
                if destination is not None:
                    break
        if destination is None and candidate.is_file() and candidate.suffix.lower() != ".md":
            destination = "_repository_assets/" + candidate.relative_to(self.root).as_posix()
            self.files.append(File.generated(self.build_config, destination, abs_src_path=str(candidate), inclusion=InclusionLevel.INCLUDED))
            self.destinations[candidate] = destination
        if destination is None:
            return value
        relative = posixpath.relpath(destination, posixpath.dirname(self.page.file.src_uri) or ".")
        return urlunsplit(("", "", quote(relative, safe="/"), url.query, url.fragment))

    def on_serve(self, server, config, builder):
        # Nonrecursive root watch discovers new top-level Markdown files without
        # watching dependencies, site output, or the virtual environment.
        server.watch(str(self.root), recursive=False)
        return server
