"""Compile and run the landing page examples, then compare them with the page."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
LO = ROOT / 'bin/lo'
EXAMPLES = ('todos', 'greet', 'fit', 'share')
NOTES = 'Release notes\nTODO update the changelog\nBuild is green\nTODO tag the release\nTODO tell the team\n'
TIMEOUT_SECONDS = 60


class Page(HTMLParser):
    """Collect each example source and the output lines of each checked terminal block."""

    def __init__(self) -> None:
        super().__init__()
        self.sources: dict[str, str] = {}
        self.outputs: dict[str, str] = {}
        self.current: tuple[dict[str, str], str, str] | None = None
        self.command = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.command = dict(attrs).get('class') == 'cmd'
        for name, target in (('data-source', self.sources), ('data-check', self.outputs)):
            if value := dict(attrs).get(name):
                target[value] = ''
                self.current = (target, value, tag)

    def handle_endtag(self, tag: str) -> None:
        self.command = False
        if self.current and tag == self.current[2]:
            self.current = None

    def handle_data(self, data: str) -> None:
        if self.current and not self.command:
            target, name, _ = self.current
            target[name] += data


def run(arguments: list[str], cwd: Path) -> str:
    result = subprocess.run(arguments, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            timeout=TIMEOUT_SECONDS, check=False)
    return (result.stdout + result.stderr).strip()


def post(address: str, body: bytes) -> str:
    try:
        with urllib.request.urlopen(f'http://{address}', data=body, timeout=TIMEOUT_SECONDS) as response:
            return response.read().decode().strip()
    except urllib.error.HTTPError as error:
        return error.read().decode().strip()


def observe(work: Path, toolchain: Path) -> dict[str, str]:
    """Return the actual text for each terminal block, keyed by its page name."""
    def build(name: str) -> None:
        source = work / f'{name}.lo'
        # Port 0 selects a free port, so a busy port 8080 cannot fail the check.
        source.write_text((SITE / 'examples' / source.name).read_text().replace('Server.new(8080,', 'Server.new(0,'))
        report = run([str(LO), 'build', source.name, '--toolchain', str(toolchain), '--output', name], work)
        if not (work / name).is_file():
            raise ValueError(f'build {source.name}: {report}')

    with ThreadPoolExecutor(len(EXAMPLES)) as pool:
        list(pool.map(build, EXAMPLES))
    (work / 'notes.txt').write_text(NOTES)
    observed = {'todos-inspect': run([str(LO), 'inspect', 'todos.lo'], work),
                'todos-none': run(['./todos', 'run'], work),
                'todos-read': run(['./todos', 'run', '--read-root', '.'], work)}
    if (work / 'todos.txt').exists():
        raise ValueError('a denied write created todos.txt')
    observed['todos-both'] = '\n'.join((run(['./todos', 'run', '--read-root', '.', '--write-root', '.'], work),
                                        (work / 'todos.txt').read_text().strip()))
    observed['fit'] = run(['./fit', 'run'], work)
    broken = work / 'broken'
    broken.mkdir()
    (broken / 'share.lo').write_text((work / 'share.lo').read_text().replace(' onError NoShare', ''))
    observed['share-broken'] = run([str(LO), 'check', 'share.lo'], broken)
    server = subprocess.Popen(['./greet', 'serve', '--listen', '0'], cwd=work, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        assert server.stdout is not None
        address = server.stdout.readline().strip().removeprefix('listening ')
        observed['greet'] = '\n'.join(('listening 127.0.0.1:8080', post(address, b'{"name": "Ada"}'),
                                       post(address, b'{"title": "Dr"}')))
    finally:
        server.terminate()
        server.wait(timeout=TIMEOUT_SECONDS)
    return {name: text.replace(str(work), '/work') for name, text in observed.items()}


def differences(page: Page, observed: dict[str, str]) -> list[str]:
    """Report page text that the examples or their actual output do not contain."""
    found = [f'source differs: {name}' for name, text in page.sources.items()
             if text.strip() != (SITE / name).read_text().strip()]
    found += [f'page does not show the example: {name}' for name in EXAMPLES
              if f'examples/{name}.lo' not in page.sources]
    if page.outputs.keys() != observed.keys():
        found.append(f'checked outputs differ: {sorted(page.outputs.keys() ^ observed.keys())}')
    for name, shown in page.outputs.items():
        remaining = observed.get(name, '')
        pieces = [part.strip() for line in shown.splitlines() for part in line.split('…')]
        for piece in filter(None, pieces):
            _, separator, remaining = remaining.partition(piece)
            if not separator:
                found.append(f'{name}: actual output lacks {piece!r}')
                break
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--toolchain', required=True, type=Path)
    toolchain = parser.parse_args().toolchain.resolve()
    page = Page()
    page.feed((SITE / 'index.html').read_text())
    with tempfile.TemporaryDirectory(prefix='site-', dir=os.environ['LO_BUILD_ROOT']) as temporary:
        found = differences(page, observe(Path(temporary).resolve(), toolchain))
    for message in found:
        print(f'site: {message}', file=sys.stderr)
    if not found:
        print(f'site: {len(page.sources)} examples and {len(page.outputs)} outputs match')
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())
