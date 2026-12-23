"""Public preparation CLI integration tests."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import threading
from urllib.parse import urlsplit

import pytest

from tools.testsession import shared_runtime

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / 'tools/nativeruntime/prepare.py'


@pytest.fixture
def missing_state(tmp_path: Path) -> Path:
    assert tmp_path.resolve().is_relative_to(ROOT / '_scratch')
    return tmp_path / 'missing'


def test_default_make_preparation_includes_linux_platform() -> None:
    result = subprocess.run(['make', '--no-print-directory', '-n', 'prepare-native-runtime'],
                            cwd=ROOT, env=dict(os.environ, CI='1'), stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    command, = [shlex.split(line) for line in result.stdout.splitlines()
                if 'tools/nativeruntime/prepare.py' in line]
    assert '--download' in command
    assert '--platform' in command


def invoke(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, '-B', str(CLI), *arguments], cwd=ROOT,
                          env=dict(os.environ, CI='1'), stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, check=False)


def test_missing_archives_require_explicit_download(missing_state: Path) -> None:
    result = invoke('--state', str(missing_state))
    assert result.returncode == 1
    assert 'llvm.tar.xz from https://github.com/llvm/' in result.stderr
    assert 'requires --download' in result.stderr


def test_state_must_be_in_scratch() -> None:
    result = invoke('--state', str(ROOT / 'tools/invalid-state'))
    assert result.returncode == 1
    assert 'preparation state must be under Lo/_scratch' in result.stderr


def test_runtime_build_requires_prepared_compiler(missing_state: Path) -> None:
    result = subprocess.run([sys.executable, '-B', str(CLI.with_name('build.py')),
                             '--preparation', str(missing_state), '--output', str(missing_state / 'distribution')],
                            cwd=ROOT, env=dict(os.environ, CI='1'), stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, check=False)
    assert result.returncode == 1
    assert 'missing prepared Rust receipt' in result.stderr


def test_runtime_build_uses_prepared_host_linker(tmp_path: Path) -> None:
    import json
    import pytest

    supplied = os.environ.get('LO_NATIVE_PREPARATION')
    if supplied is None:
        pytest.skip('LO_NATIVE_PREPARATION selects the prepared compiler inputs')
    state = (ROOT / supplied).resolve()
    assert state.is_relative_to(ROOT / '_scratch')
    assert tmp_path.resolve().is_relative_to(ROOT / '_scratch')
    canonical = [state / 'distribution' / name for name in ('toolchain.json', 'build-receipt.json')]
    original = {path: path.read_bytes() if path.is_file() else None for path in canonical}
    output, shared = shared_runtime.output(tmp_path / 'runtime-distribution')
    arguments = [sys.executable, '-B', str(CLI.with_name('build.py')),
                 '--preparation', str(state), '--output', str(output)]
    if shared:
        arguments.append('--metal')
    result = subprocess.run(arguments,
                            cwd=ROOT, env=dict(os.environ, CI='1'), stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    assert {path: path.read_bytes() if path.is_file() else None for path in canonical} == original
    manifest = json.loads((output / 'toolchain.json').read_text())
    assert set(manifest['targets']) == {'darwin/arm64', 'linux/arm64'}
    if shared:
        assert manifest['metal']['target'] == 'darwin/arm64'
    receipt = json.loads((output / 'build-receipt.json').read_text())
    environment = receipt['cargo_environment']
    assert environment['CARGO_TARGET_AARCH64_APPLE_DARWIN_LINKER'] == str(state / 'host-linker/linker')
    assert environment['SDKROOT'] == str(state / 'host-linker/sdk')
    assert receipt['host_linker']['source']['path'] == 'tools/nativeruntime/host_linker.c'
    if shared:
        assert receipt['metal']['manifest']['path'] == 'runtime/metal/manifest.json'


def test_guest_runner_rejects_missing_executable(missing_state: Path) -> None:
    result = subprocess.run([sys.executable, '-B', str(CLI.with_name('run.py')),
                             '--preparation', str(missing_state), str(missing_state / 'missing')],
                            cwd=ROOT, env=dict(os.environ, CI='1'), stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, check=False)
    assert result.returncode == 1
    assert 'missing guest executable' in result.stderr


def test_software_guest_preserves_process_contract() -> None:
    import json
    import tempfile
    import pytest

    supplied = os.environ.get('LO_NATIVE_PREPARATION')
    if supplied is None:
        pytest.skip('LO_NATIVE_PREPARATION selects the prepared software guest')
    state = (ROOT / supplied).resolve()
    assert state.is_relative_to(ROOT / '_scratch')
    distribution = state / 'distribution'
    record = json.loads((distribution / 'toolchain.json').read_text())
    target = record['targets']['linux/arm64']
    with tempfile.TemporaryDirectory(prefix='process-contract-', dir=state) as temporary:
        work = Path(temporary)
        object_path = work / 'probe.o'
        executable = work / 'probe'
        compile_result = subprocess.run([str(distribution / record['compiler']['path']),
                                         '--target=aarch64-unknown-linux-gnu', '-c',
                                         str(CLI.with_name('guest_probe.c')), '-o', str(object_path)],
                                        cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, check=False)
        assert compile_result.returncode == 0, compile_result.stderr
        values = {'{object}': str(object_path), '{runtime}': str(distribution / target['runtime']['path']),
                  '{output}': str(executable),
                  **{'{input:' + name + '}': str(distribution / pin['path'])
                     for name, pin in target['inputs'].items()}}
        linked = subprocess.run([str(distribution / target['linker']['path']),
                                 *[values.get(arg, arg) for arg in target['link_args']]],
                                cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, check=False)
        assert linked.returncode == 0, linked.stderr
        result = subprocess.run([sys.executable, '-B', str(CLI.with_name('run.py')),
                                 '--preparation', str(state), str(executable), 'ARG'],
                                cwd=ROOT, input=b'stdin\n', capture_output=True, timeout=120, check=False)
        assert result.returncode == 9, result.stderr
        assert result.stdout == b'stdout\nARGstdin\n'
        assert result.stderr == b'stderr\n'


def test_native_import_scan_uses_native_archive_symbols() -> None:
    import json
    import pytest

    supplied = os.environ.get('LO_NATIVE_PREPARATION')
    if supplied is None:
        pytest.skip('LO_NATIVE_PREPARATION selects the native runtime archive')
    state = (ROOT / supplied).resolve()
    assert state.is_relative_to(ROOT / '_scratch')
    result = subprocess.run([sys.executable, '-B', str(CLI.with_name('discover_imports.py')),
                             '--nm', str(state / 'tools/bin/llvm-nm'), '--archive',
                             str(state / 'distribution/runtime/aarch64-apple-darwin/liblo_runtime.a')],
                            cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    record = json.loads(result.stdout)
    assert {'__Unwind_Resume', '__tlv_bootstrap', '_bzero'} <= set(record['symbols'])
    assert set(record['program_symbols']) == {'_lo_entry', '_lo_program_flow_count', '_lo_program_flows',
                                               '_lo_program_metadata', '_lo_program_metadata_size'}


def test_corrupt_pinned_archive_is_rejected(missing_state: Path) -> None:
    import tempfile

    missing_state.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='corrupt-archive-', dir=missing_state.parent) as temporary:
        state = Path(temporary)
        (state / 'rustc.tar.xz').write_bytes(b'not the pinned compiler')
        result = invoke('--state', str(state), '--rust-only')
        assert result.returncode == 1
        assert 'archive does not match pin: rustc.tar.xz from https://static.rust-lang.org/' in result.stderr


def test_preparation_reuses_frozen_compiler_files() -> None:
    import json
    import pytest

    supplied = os.environ.get('LO_NATIVE_PREPARATION')
    if supplied is None:
        pytest.skip('LO_NATIVE_PREPARATION selects the frozen compiler prefix')
    state = (ROOT / supplied).resolve()
    assert state.is_relative_to(ROOT / '_scratch')
    record = json.loads((state / 'rust.json').read_text())
    compiler = ROOT / record['rustc']['path']
    stdlib = next((ROOT / record['prefix'] / 'lib/rustlib/aarch64-apple-darwin/lib').glob('liballoc-*.rlib'))
    before = {path: path.stat().st_mtime_ns for path in (compiler, stdlib)}
    result = invoke('--state', str(state), '--rust-only')
    assert result.returncode == 0, result.stderr
    assert {path: path.stat().st_mtime_ns for path in before} == before


def test_runtime_build_rejects_undeclared_cargo_controls(missing_state: Path) -> None:
    wrapper = str(missing_state / 'undeclared-wrapper')
    controls = {'RUSTFLAGS': '-Copt-level=3', 'CARGO_ENCODED_RUSTFLAGS': '-Copt-level=3',
                'RUSTC_WRAPPER': wrapper, 'RUSTC_WORKSPACE_WRAPPER': wrapper,
                'CARGO_BUILD_RUSTFLAGS': '-Copt-level=3', 'CARGO_PROFILE_RELEASE_OPT_LEVEL': '3',
                'CARGO_PROFILE_RELEASE_PANIC': 'unwind', 'CARGO_PROFILE_RELEASE_LTO': 'true',
                'CARGO_PROFILE_RELEASE_BUILD_OVERRIDE_OPT_LEVEL': '3'}
    baseline = {name: value for name, value in os.environ.items()
                if name not in controls and not name.startswith('CARGO_PROFILE_')}
    for name, value in controls.items():
        environment = dict(baseline, CI='1')
        environment[name] = value
        result = subprocess.run([sys.executable, '-B', str(CLI.with_name('build.py')),
                                 '--preparation', str(missing_state), '--output', str(missing_state / 'distribution')],
                                cwd=ROOT, env=environment, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, check=False)
        assert result.returncode == 1
        assert f'undeclared Cargo build control: {name}' in result.stderr


def test_metal_build_rejects_linux_only_target(tmp_path: Path) -> None:
    supplied = os.environ.get('LO_NATIVE_PREPARATION')
    if supplied is None:
        pytest.skip('LO_NATIVE_PREPARATION selects the native producer inputs')
    state = (ROOT / supplied).resolve()
    output = tmp_path / 'rejected-distribution'
    result = subprocess.run([sys.executable, '-B', str(CLI.with_name('build.py')),
                             '--preparation', str(state), '--output', str(output),
                             '--target', 'linux/arm64', '--metal'],
                            cwd=ROOT, env=dict(os.environ, CI='1'), stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, check=False)
    assert result.returncode == 1
    assert 'Metal requires the darwin/arm64 runtime target' in result.stderr
    assert not (output / 'toolchain.json').exists()


def test_metal_bridge_declarations_match_runtime_abi(tmp_path: Path) -> None:
    import ctypes
    import json

    supplied = os.environ.get('LO_NATIVE_PREPARATION')
    if supplied is None or sys.platform != 'darwin':
        pytest.skip('Darwin native preparation selects the declared Objective-C ABI')
    state = (ROOT / supplied).resolve()
    tools = json.loads((state / 'tools.json').read_text())['tools']
    compiler = ROOT / tools['clang']['path']
    source = tmp_path / 'metal-abi.m'
    source.write_text('#import <Metal/Metal.h>\n#include "metal_bridge.h"\n'
                      '_Static_assert(sizeof(MTLSize)==24,"MTLSize");\n'
                      '_Static_assert(sizeof(LoMetalOperation)==160,"LoMetalOperation");\n'
                      '_Static_assert(sizeof(LoMetalError)==516,"LoMetalError");\n'
                      'const char *abi[]={@encode(BOOL),@encode(NSUInteger),@encode(MTLGPUFamily),'
                      '@encode(MTLSize),@encode(MTLCommandBufferStatus)};\n')
    module = tmp_path / 'metal-abi.ll'
    result = subprocess.run([str(compiler), '-target', 'aarch64-apple-darwin',
                             '-mmacosx-version-min=27.0', '-nostdinc', '-fblocks', '-Werror',
                             '-I' + str(ROOT / 'runtime/native/include'),
                             '-I' + str(ROOT / 'runtime/native/include/darwin'),
                             '-I' + str(ROOT / 'runtime/native/host/metal'), '-S', '-emit-llvm',
                             str(source), '-o', str(module)], cwd=ROOT,
                            env=dict(os.environ, CI='1'), stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    declaration = module.read_text()
    for encoding in ('B', 'Q', 'q', '{?=QQQ}'):
        assert 'c"' + encoding + '\\00"' in declaration

    # Protocol metadata requires no device discovery or GPU command submission.
    ctypes.CDLL('/System/Library/Frameworks/Metal.framework/Versions/A/Metal')
    runtime = ctypes.CDLL('/usr/lib/libobjc.A.dylib')

    class Method(ctypes.Structure):
        _fields_ = [('name', ctypes.c_void_p), ('types', ctypes.c_char_p)]

    runtime.objc_getProtocol.argtypes = [ctypes.c_char_p]
    runtime.objc_getProtocol.restype = ctypes.c_void_p
    runtime.sel_registerName.argtypes = [ctypes.c_char_p]
    runtime.sel_registerName.restype = ctypes.c_void_p
    runtime.protocol_getMethodDescription.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                                     ctypes.c_bool, ctypes.c_bool]
    runtime.protocol_getMethodDescription.restype = Method
    expected = {
        ('MTLDevice', 'supportsFamily:'): 'B24@0:8q16',
        ('MTLDevice', 'hasUnifiedMemory'): 'B16@0:8',
        ('MTLDevice', 'newBufferWithLength:options:'): '@32@0:8Q16Q24',
        ('MTLComputeCommandEncoder', 'dispatchThreads:threadsPerThreadgroup:'): 'v64@0:8{?=QQQ}16{?=QQQ}40',
        ('MTLComputeCommandEncoder', 'setBuffer:offset:atIndex:'): 'v40@0:8@16Q24Q32',
        ('MTLComputeCommandEncoder', 'setBytes:length:atIndex:'): 'v40@0:8r^v16Q24Q32',
        ('MTLBuffer', 'contents'): '^v16@0:8',
        ('MTLBuffer', 'allocatedSize'): 'Q16@0:8',
        ('MTLCommandBuffer', 'status'): 'Q16@0:8',
    }
    for (protocol, selector), encoding in expected.items():
        handle = runtime.objc_getProtocol(protocol.encode())
        assert handle, protocol
        method = runtime.protocol_getMethodDescription(handle, runtime.sel_registerName(selector.encode()), True, True)
        assert method.types is not None, (protocol, selector)
        assert method.types.decode() == encoding, (protocol, selector, method.types)


PAYLOAD = b'pinned archive payload'


@contextmanager
def archive_server(handler: type[http.server.BaseHTTPRequestHandler]) -> Iterator[str]:
    """Serve controlled archive responses on a local origin."""
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}'
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def prepare_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, url: str) -> int:
    import prepare as preparation

    assert tmp_path.resolve().is_relative_to(ROOT / '_scratch')
    lock = tmp_path / 'preparation.lock.json'
    lock.write_text(json.dumps({'artifacts': [
        {'archive': 'llvm.tar.xz', 'url': url, 'bytes': len(PAYLOAD), 'sha256': hashlib.sha256(PAYLOAD).hexdigest()},
    ]}))
    monkeypatch.setattr(preparation, 'LOCK', lock)
    monkeypatch.setattr(sys, 'argv', [str(CLI), '--state', str(tmp_path / 'state'), '--download'])
    return preparation.main()


def assert_download_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    status: int, declared: int, body: bytes, reason: str,
) -> None:
    requests: list[str] = []

    class RejectedArchive(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            requests.append(self.path)
            self.send_response(status)
            self.send_header('Content-Length', str(declared))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, message: str, *arguments: object) -> None:
            pass

    with archive_server(RejectedArchive) as origin:
        url = f'{origin}/llvm.tar.xz'
        assert prepare_download(tmp_path, monkeypatch, url) == 1
    diagnostic = capsys.readouterr().err
    assert 'llvm.tar.xz' in diagnostic
    assert url in diagnostic
    assert reason in diagnostic
    assert requests == ['/llvm.tar.xz']
    assert not (tmp_path / 'state/llvm.tar.xz').exists()


def test_download_failure_identifies_archive_and_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    assert_download_is_rejected(tmp_path, monkeypatch, capsys, 404, 0, b'', 'HTTP Error 404')


@pytest.mark.parametrize('body', [
    pytest.param(PAYLOAD[:4], id='truncated'),
    pytest.param(PAYLOAD[::-1], id='altered'),
])
def test_unpinned_download_identifies_archive_and_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], body: bytes,
) -> None:
    assert_download_is_rejected(tmp_path, monkeypatch, capsys, 200, len(PAYLOAD), body, 'does not match pin')


def test_registry_authorization_stays_at_the_registry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    import prepare as preparation

    requests: list[tuple[str, str | None]] = []

    class Registry(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            requests.append((self.path, self.headers.get('Authorization')))
            if self.path == '/blob':
                self.send_response(307)
                self.send_header('Location', '/storage')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            self.send_response(200)
            self.send_header('Content-Length', str(len(PAYLOAD)))
            self.end_headers()
            self.wfile.write(PAYLOAD)

        def log_message(self, message: str, *arguments: object) -> None:
            pass

    monkeypatch.setitem(preparation.HOST_AUTHORIZATION, '127.0.0.1', 'Bearer anonymous')
    with archive_server(Registry) as origin:
        # The accepted payload is not an LLVM archive, so preparation stops after the verified download.
        assert prepare_download(tmp_path, monkeypatch, f'{origin}/blob') == 1
    capsys.readouterr()
    assert requests == [('/blob', 'Bearer anonymous'), ('/storage', None)]
    assert (tmp_path / 'state/llvm.tar.xz').read_bytes() == PAYLOAD


def test_platform_archives_use_retained_locations() -> None:
    pins = json.loads(CLI.with_name('platform.lock.json').read_text())['artifacts']
    assert len({pin['archive'] for pin in pins}) == len(pins)
    for pin in pins:
        location = urlsplit(pin['url'])
        assert location.scheme == 'https', pin['url']
        if location.hostname == 'ghcr.io':
            assert location.path.endswith('/blobs/sha256:' + pin['sha256']), pin['url']
        elif location.hostname == 'snapshot.debian.org':
            assert re.match(r'/archive/debian/\d{8}T\d{6}Z/pool/', location.path), pin['url']
        else:
            assert location.hostname == 'dl-cdn.alpinelinux.org', pin['url']
            assert re.match(r'/alpine/v[\d.]+/releases/aarch64/netboot-\d+\.\d+\.\d+/', location.path), pin['url']
