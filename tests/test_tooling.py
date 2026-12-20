import os
import socket
import time
import urllib.request
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

CLI = str(Path(sys.executable).parent / ('3neti-docs.exe' if os.name == 'nt' else '3neti-docs'))


class DocumentationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)

    def write(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        return target

    def build(self, success=True, *args):
        result = subprocess.run([CLI, 'build', '--repo-root', str(self.root), '--strict', *args], text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def test_root_only_and_exclusions(self):
        self.write('README.md', '# Welcome\n[Tasks](TODO.md)')
        self.write('TODO.md', '# Tasks')
        self.write('ARCHITECTURE.md', '# Architecture')
        self.write('.secret.md', '# Secret')
        self.write('node_modules/package/README.md', '# Dependency')
        self.build()
        self.assertIn('Welcome', (self.root / 'site/index.html').read_text())
        self.assertTrue((self.root / 'site/repository/TODO/index.html').exists())
        self.assertTrue((self.root / 'site/repository/ARCHITECTURE/index.html').exists())
        self.assertFalse((self.root / 'site/node_modules').exists())
        self.assertFalse((self.root / 'site/repository/.secret').exists())

    def test_docs_only(self):
        self.write('docs/index.md', '# Documentation')
        self.write('docs/guide.md', '# Guide')
        self.build()
        self.assertTrue((self.root / 'site/guide/index.html').is_file())

    def test_combined_links_assets_and_homepage(self):
        self.write('README.md', '# Package\n[Guide](docs/guide.md#details)\n![Logo](images/logo.svg)')
        self.write('docs/index.md', '# Documentation')
        self.write('docs/README.md', '# Duplicate')
        self.write('docs/guide.md', '# Guide\n## Details\n[Package](../README.md)\n[Home](README.md)')
        self.write('images/logo.svg', '<svg xmlns="http://www.w3.org/2000/svg"/>')
        self.build()
        self.assertIn('Documentation', (self.root / 'site/index.html').read_text())
        page = (self.root / 'site/repository/index.html').read_text()
        self.assertIn('../guide/#details', page)
        self.assertTrue((self.root / 'site/_repository_assets/images/logo.svg').is_file())
        self.assertIn('../repository/', (self.root / 'site/guide/index.html').read_text())

    def test_reserved_collision(self):
        self.write('docs/repository/page.md', '# Collision')
        self.assertIn('Reserved documentation path', self.build(False).stderr)

    def test_external_symlink_rejected(self):
        self.write('docs/index.md', '# Docs')
        (self.root / 'README.md').symlink_to(Path(__file__).resolve())
        self.assertIn('escapes repository', self.build(False).stderr)

    def test_external_asset_rejected(self):
        self.write('README.md', '# Docs\n[Outside](../outside.txt)')
        self.assertIn('escapes repository', self.build(False).stderr)

    def test_hidden_asset_rejected(self):
        self.write('README.md', '# Docs\n[Secret](.env)')
        self.write('.env', 'secret')
        self.assertIn('excluded path', self.build(False).stderr)

    def test_directory_symlink_rejected_before_discovery(self):
        self.write('docs/index.md', '# Docs')
        (self.root / 'docs/loop').symlink_to(self.root / 'docs', target_is_directory=True)
        self.assertIn('Symlinked documentation directories', self.build(False).stderr)

    def test_missing_explicit_configuration(self):
        result = self.build(False, '--config-file', 'missing.yml')
        self.assertIn('Configuration does not exist', result.stderr)

    def test_custom_configuration_and_include_root_override(self):
        self.write('README.md', '# Package')
        self.write('manual/index.md', '# Manual')
        self.write('mkdocs.yml', 'site_name: Example\ndocs_dir: manual\nplugins:\n  - docs-tooling:\n      include_root: false\n  - search\n  - awesome-nav\n')
        self.build()
        self.assertFalse((self.root / 'site/repository/index.html').exists())
        self.assertIn('Manual', (self.root / 'site/index.html').read_text())

    def test_nested_configuration_paths_and_theme_override(self):
        self.write('settings/manual/index.md', '# Nested docs')
        self.write('settings/overrides/main.html', '{% extends "base.html" %}{% block content %}OVERRIDE_OK{{ super() }}{% endblock %}')
        self.write('settings/hooks.py', 'def on_page_markdown(markdown, **kwargs):\n    return markdown + \"\\nHOOK_OK\"\n')
        self.write('settings/base.yml', 'site_name: Inherited\ntheme:\n  name: material\n  custom_dir: overrides\n  features: []\n')
        self.write('settings/mkdocs.yml', 'INHERIT: base.yml\nhooks:\n  - hooks.py\ndocs_dir: manual\nsite_dir: output\nplugins:\n  docs-tooling: null\n  search: null\n  awesome-nav: null\n')
        self.build(True, '--config-file', 'settings/mkdocs.yml')
        html = (self.root / 'settings/output/index.html').read_text()
        self.assertIn('OVERRIDE_OK', html)
        self.assertIn('HOOK_OK', html)
        self.assertIn('Inherited', html)
        self.assertTrue((self.root / 'settings/output/search/search_index.json').exists())

    def test_cli_paths_are_repository_relative(self):
        self.write('manual/index.md', '# Manual')
        self.write('settings/mkdocs.yml', 'site_name: Nested\n')
        self.build(True, '--config-file', 'settings/mkdocs.yml', '--docs-dir', 'manual', '--site-dir', 'output')
        self.assertTrue((self.root / 'output/index.html').exists())

    def test_yaml_tags_and_alternate_filename(self):
        self.write('docs/index.md', '# Tags')
        self.write('mkdocs.yaml', 'site_name: !ENV [DOCS_TOOLING_TEST_UNSET, Tagged]\nextra:\n  config_path: !relative $config_dir\nmarkdown_extensions:\n  - pymdownx.superfences:\n      custom_fences:\n        - name: mermaid\n          class: mermaid\n          format: !!python/name:pymdownx.superfences.fence_code_format\n')
        self.build()
        self.assertIn('Tagged', (self.root / 'site/index.html').read_text())

    def test_explicit_mkdocs_theme_is_preserved(self):
        self.write('docs/index.md', '# Theme')
        self.write('mkdocs.yml', 'site_name: Classic\ntheme: mkdocs\n')
        self.build()
        html = (self.root / 'site/index.html').read_text()
        self.assertIn('bootstrap', html)
        self.assertNotIn('md-header', html)

    def test_navigation_symlink_rejected(self):
        self.write('docs/index.md', '# Docs')
        target = self.write('navigation.yml', "nav: ['*']")
        (self.root / 'docs/.nav.yml').symlink_to(target)
        self.assertIn('Symlinked navigation metadata', self.build(False).stderr)

    def test_internal_root_symlink_keeps_public_filename(self):
        target = self.write('notes/content.txt', '# Linked root page')
        (self.root / 'README.md').symlink_to(target)
        self.build()
        self.assertIn('Linked root page', (self.root / 'site/index.html').read_text())

    def test_excluded_navigation_metadata_is_not_loaded(self):
        self.write('docs/index.md', '# Docs')
        self.write('docs/vendor/.nav.yml', 'invalid: [')
        self.write('docs/vendor/private.md', '# Private')
        self.build()
        self.assertFalse((self.root / 'site/vendor').exists())

    def test_root_url_collision_rejected(self):
        self.write('docs/index.md', '# Docs')
        self.write('README.md', '# Root readme')
        self.write('index.md', '# Root index')
        self.assertIn('Conflicting documentation URL', self.build(False).stderr)

    def test_directory_reference_and_encoded_asset(self):
        self.write('README.md', '# Root\n[Guide](docs/guide/)\n[Download][file]\n\n[file]: <assets/a%20b.txt?download=1#data>')
        self.write('docs/guide/index.md', '# Guide')
        self.write('assets/a b.txt', 'download')
        self.build()
        html = (self.root / 'site/index.html').read_text()
        self.assertIn('href="guide/"', html)
        self.assertIn('_repository_assets/assets/a%20b.txt?download=1#data', html)

    def test_ordinary_mkdocs_relative_repo_root(self):
        self.write('README.md', '# Root')
        self.write('settings/manual/index.md', '# Docs')
        config = self.write('settings/mkdocs.yml', 'site_name: Native\ndocs_dir: manual\ntheme: material\nplugins:\n  - docs-tooling:\n      repo_root: ..\n  - search\n  - awesome-nav\n')
        result = subprocess.run([sys.executable, '-m', 'mkdocs', 'build', '--strict', '-f', str(config)], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.root / 'settings/site/repository/index.html').exists())

    def test_serve_rebuild_reads_source_configuration(self):
        from docs_tooling.cli import ConfigurationStream
        from mkdocs.commands.serve import serve

        self.write('docs/index.md', '# First')
        config = self.write('settings/mkdocs.yml', 'site_name: BeforeReload\ndocs_dir: ../docs\n')
        source = ConfigurationStream(config, self.root, self.root / 'empty')
        case = self

        class Server:
            def __init__(self, builder, root, **kwargs):
                self.builder, self.root = builder, Path(root)
                self.watched = []

            def watch(self, path, **kwargs):
                self.watched.append(path)

            def serve(self, **kwargs):
                case.assertIn(str(config), self.watched)
                config.write_text('site_name: AfterReload\ndocs_dir: ../docs\ntheme: mkdocs\n')
                self.builder()
                html = (self.root / 'index.html').read_text()
                case.assertIn('AfterReload', html)
                case.assertIn('bootstrap', html)
                case.write('NEW.md', '# Added root page')
                self.builder()
                case.assertTrue((self.root / 'repository/NEW/index.html').exists())
                (case.root / 'NEW.md').unlink()
                self.builder()
                case.assertFalse((self.root / 'repository/NEW/index.html').exists())

            def shutdown(self):
                pass

        with patch('mkdocs.commands.serve.LiveReloadServer', Server):
            serve(config_file=source, strict=True)

    def test_configuration_and_markdown_live_reload(self):
        self.write('docs/index.md', '# Original content')
        config = self.write('settings/mkdocs.yml', 'site_name: BeforeReload\ndocs_dir: ../docs\n')
        with socket.socket() as sock:
            try:
                sock.bind(('127.0.0.1', 0))
            except PermissionError:
                self.skipTest('Sandbox prohibits binding a localhost server')
            port = sock.getsockname()[1]
        with tempfile.TemporaryFile(mode='w+') as log:
            process = subprocess.Popen([CLI, 'serve', '--repo-root', str(self.root), '--config-file', str(config), '--dev-addr', f'127.0.0.1:{port}'], stdout=log, stderr=log)
            try:
                def wait_for(path, text, present=True):
                    deadline = time.monotonic() + 15
                    while time.monotonic() < deadline:
                        try:
                            with urllib.request.urlopen(f'http://127.0.0.1:{port}/{path}', timeout=1) as response:
                                html = response.read().decode()
                            if (text in html) == present:
                                return
                        except (OSError, ValueError):
                            pass
                        if process.poll() is not None:
                            break
                        time.sleep(0.1)
                    log.flush()
                    log.seek(0)
                    self.fail('Live reload failed: ' + log.read())
                wait_for('', 'BeforeReload')
                config.write_text('site_name: AfterReload\ndocs_dir: ../docs\n')
                wait_for('', 'AfterReload')
                self.write('docs/index.md', '# Updated content')
                wait_for('', 'Updated content')
                self.write('NEW.md', '# Added root page')
                wait_for('repository/NEW/', 'Added root page')
                (self.root / 'NEW.md').unlink()
                wait_for('', 'Added root page', present=False)
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == '__main__':
    unittest.main()
