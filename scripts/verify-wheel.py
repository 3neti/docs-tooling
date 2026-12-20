"""Install a wheel and run this project's tests outside the source checkout."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import venv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wheel', type=Path)
    args = parser.parse_args()
    wheel = args.wheel.resolve(strict=True)
    project = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix='docs-tooling-wheel-') as temporary:
        root = Path(temporary)
        environment = root / 'venv'
        venv.EnvBuilder(with_pip=True).create(environment)
        python = environment / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        def run(*arguments):
            subprocess.run([str(python), *arguments], cwd=root, check=True)
        run('-m', 'pip', 'install', str(wheel))
        run('-m', 'pip', 'check')
        run('-c', 'from pathlib import Path; import sys, docs_tooling; '
            'from importlib.resources import files; '
            'assert Path(docs_tooling.__file__).is_relative_to(Path(sys.prefix)); '
            'assert files("docs_tooling").joinpath("defaults.yml").is_file(); '
            'assert files("docs_tooling").joinpath("assets/mermaid-init.js").is_file(); '
            'print("Installed package:", docs_tooling.__file__)')
        shutil.copytree(project / 'tests', root / 'tests', ignore=shutil.ignore_patterns('__pycache__'))
        run('-m', 'unittest', 'discover', '-s', 'tests', '-v')


if __name__ == '__main__':
    main()
