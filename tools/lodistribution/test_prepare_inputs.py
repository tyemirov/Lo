"""Download contracts for the pinned compiler distribution inputs."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import hashlib
import http.server
import json
from pathlib import Path
import re
import sys
import threading

import pytest

from tools.lodistribution import prepare as preparation

ARCHIVE = 'llvm-linux.tar.xz'
PAYLOAD = b'pinned archive payload'
SNAPSHOT = re.compile(r'https://snapshot\.debian\.org/archive/debian/\d{8}T\d{6}Z/')


@contextmanager
def archive_server(responses: list[tuple[int, bytes]]) -> Iterator[tuple[str, list[str]]]:
    """Serve the responses in order, each with the length of the complete payload."""
    requests: list[str] = []

    class Archive(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            status, body = responses[len(requests)]
            requests.append(self.path)
            self.send_response(status)
            self.send_header('Content-Length', str(len(PAYLOAD)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, message: str, *arguments: object) -> None:
            pass

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Archive)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}/upstream.tar.xz', requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def run_preparation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, url: str, *arguments: str) -> int:
    assert tmp_path.resolve().is_relative_to(preparation.ROOT / '_scratch')
    platform = tmp_path / 'platform-inputs.json'
    platform.write_text(json.dumps({'host_tools': {'aarch64-unknown-linux-gnu': {
        'url': url, 'bytes': len(PAYLOAD), 'sha256': hashlib.sha256(PAYLOAD).hexdigest()}}}))
    monkeypatch.setattr(preparation, 'PLATFORM', platform)
    monkeypatch.setattr(sys, 'argv', ['prepare.py', '--state', str(tmp_path / 'state'), *arguments])
    return preparation.main()


@pytest.mark.parametrize(('status', 'body', 'reason'), [
    pytest.param(404, b'', 'HTTP Error 404', id='missing'),
    pytest.param(200, PAYLOAD[:4], 'does not match pin', id='truncated'),
    pytest.param(200, PAYLOAD[::-1], 'does not match pin', id='altered'),
])
def test_rejected_download_identifies_archive_and_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    status: int, body: bytes, reason: str,
) -> None:
    with archive_server([(status, body)]) as (url, requests):
        assert run_preparation(tmp_path, monkeypatch, url, '--download') == 1
    diagnostic = capsys.readouterr().err
    assert ARCHIVE in diagnostic
    assert url in diagnostic
    assert reason in diagnostic
    assert requests == ['/upstream.tar.xz']
    assert not (tmp_path / 'state/downloads' / ARCHIVE).exists()
    assert not (tmp_path / 'state/prepared.json').exists()


def test_retry_downloads_again_after_a_truncated_response(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    with archive_server([(200, PAYLOAD[:4]), (200, PAYLOAD)]) as (url, requests):
        assert run_preparation(tmp_path, monkeypatch, url, '--download') == 1
        # The accepted payload is not an LLVM archive, so preparation stops after the verified download.
        assert run_preparation(tmp_path, monkeypatch, url, '--download') == 1
    capsys.readouterr()
    assert len(requests) == 2
    assert (tmp_path / 'state/downloads' / ARCHIVE).read_bytes() == PAYLOAD


def test_missing_archive_without_download_identifies_archive_and_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    with archive_server([]) as (url, requests):
        assert run_preparation(tmp_path, monkeypatch, url) == 1
    diagnostic = capsys.readouterr().err
    assert ARCHIVE in diagnostic
    assert url in diagnostic
    assert '--download' in diagnostic
    assert requests == []


def test_altered_retained_archive_identifies_archive_and_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    retained = tmp_path / 'state/downloads' / ARCHIVE
    retained.parent.mkdir(parents=True)
    retained.write_bytes(PAYLOAD[::-1])
    with archive_server([]) as (url, requests):
        assert run_preparation(tmp_path, monkeypatch, url, '--download') == 1
    diagnostic = capsys.readouterr().err
    assert ARCHIVE in diagnostic
    assert url in diagnostic
    assert 'does not match pin' in diagnostic
    assert requests == []


def test_debian_inputs_use_one_dated_snapshot() -> None:
    dependencies = json.loads(preparation.DEPENDENCIES.read_text())
    urls = [dependencies['index']['url'], dependencies['source_index']['url']]
    urls += [package['url'] for package in dependencies['packages']]
    urls += [record['url'] for source in dependencies['sources'].values() for record in source['files']]
    prefixes = {match.group() if (match := SNAPSHOT.match(url)) else url for url in urls}
    assert len(prefixes) == 1, prefixes
    assert SNAPSHOT.fullmatch(prefixes.pop())
    for package in dependencies['packages']:
        assert package['url'].endswith('/' + package['Filename'])
