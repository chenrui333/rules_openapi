"""Dry-run a release from HEAD, or package it with --output-dir (Python 3.12+)."""

import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
REPO = 'chenrui333/rules_openapi'
# Action revision called by the publish-to-bcr v1.7.0 reusable workflow.
PUBLISH = 'cebcb91f934347a6cec8a685b60d07378a8f0e2c'
CLI_SHA256 = 'e297ce791b2aa2bbb523450953d9d3f249e65fc9d2d452a04cfea532e5c97458'


def stamp(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise SystemExit(f'Expected exactly one {old!r} in {path}')
    path.write_text(text.replace(old, new))


def prepare(source, version):
    stamp(source / 'MODULE.bazel', 'module(', f'module(version = "{version}", compatibility_level = 0, ')
    consumer = source / '.bcr/test'
    stamp(consumer / 'MODULE.bazel', 'version = "0.0.0"', f'version = "{version}"')
    # The consumer's @rules_openapi load is not valid in the root //... build.
    (consumer / 'BUILD.bazel.in').rename(consumer / 'BUILD.bazel')
    (source / '.bazelignore').write_text('.bcr/test\n')


def normalize(entry):
    entry.uid = entry.gid = entry.mtime = 0
    entry.uname = entry.gname = ''
    entry.mode = 0o755 if entry.isdir() or entry.mode & 0o111 else 0o644
    return entry


def package(source, version, dest):
    dest.mkdir(exist_ok=True)
    prefix = f'rules_openapi-{version}'
    archive = dest / f'{prefix}.tar.gz'
    with archive.open('xb') as raw, gzip.GzipFile(filename='', fileobj=raw, mode='wb', mtime=0, compresslevel=9) as gz:
        with tarfile.open(fileobj=gz, mode='w') as tar:
            tar.add(source, arcname=prefix, filter=normalize)
    with archive.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').digest()
    (dest / f'{archive.name}.sha256').write_text(f'{digest.hex()}  {archive.name}\n')
    return archive, digest


def install(work, version, archive, digest, *, published=False):
    registry = work / 'registry'
    cli = work / 'publish.mjs'
    subprocess.run(['curl', '-fsSL', '-o', cli,
                    f'https://raw.githubusercontent.com/bazel-contrib/publish-to-bcr/{PUBLISH}/dist/cli/index.js'], check=True)
    with cli.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != CLI_SHA256:
            raise SystemExit('publish-to-bcr CLI checksum mismatch')
    prefix = f'rules_openapi-{version}'
    templates = work / prefix / '.bcr'
    with tarfile.open(archive) as tar:
        tar.extractall(work, members=[m for m in tar if m.name.startswith(f'{prefix}/.bcr/')], filter='data')
        module = tar.extractfile(f'{prefix}/MODULE.bazel').read()
        tar.extract(f'{prefix}/.bazelversion', work, filter='data')
    subprocess.run(['node', cli, 'create-entry', f'--github-repository={REPO}',
                    f'--local-artifact-path={archive.parent}', f'--local-registry={registry}',
                    f'--templates-dir={templates}', f'--module-version={version}', f'--tag=v{version}'], check=True)
    entry = registry / 'modules' / 'rules_openapi' / version
    if (entry / 'MODULE.bazel').read_bytes() != module:
        raise SystemExit('Registry and archive MODULE.bazel differ')
    source = entry / 'source.json'
    info = json.loads(source.read_text())
    if info != {
        'url': f'https://github.com/{REPO}/releases/download/v{version}/{archive.name}',
        'strip_prefix': prefix,
        'integrity': 'sha256-' + base64.b64encode(digest).decode(),
    }:
        raise SystemExit(f'Unexpected registry source: {info}')
    # Only the unpublished candidate uses local transport. A real submission
    # must also work via the release URL with exactly the verified digest.
    if not published:
        info['url'] = archive.as_uri()
        source.write_text(json.dumps(info))
    consumer = templates / 'test'
    (work / prefix / '.bazelversion').rename(consumer / '.bazelversion')
    subprocess.run([
        'bazel', '--batch', '--ignore_all_rc_files', f'--output_base={work}/output',
        'build', '--enable_bzlmod', '--lockfile_mode=off', '--check_direct_dependencies=error',
        f'--registry={registry.as_uri()}', '--registry=https://bcr.bazel.build',
        '--tool_java_runtime_version=local_jdk', '--sandbox_default_allow_network=false', '//:client',
    ], cwd=consumer, check=True)
    with ZipFile(consumer / 'bazel-bin/client_codegen.srcjar') as jar:
        if b'String getSerial()' not in jar.read('src/main/java/registry/model/Widget.java'):
            raise SystemExit('Missing generated Widget.serial getter')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version', help='X.Y.Z, without the tag prefix')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--output-dir', type=Path, help='Package only, without running the installation test')
    mode.add_argument('--verify-archive', type=Path, help='Install a published archive with its adjacent .sha256 file')
    args = parser.parse_args()
    if not re.fullmatch(r'(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}', args.version):
        parser.error('expected a release version X.Y.Z')
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        if args.verify_archive:
            archive = args.verify_archive.resolve()
            if archive.name != f'rules_openapi-{args.version}.tar.gz':
                parser.error('archive filename does not match the requested version')
            with archive.open('rb') as f:
                digest = hashlib.file_digest(f, 'sha256').digest()
            if Path(f'{archive}.sha256').read_text() != f'{digest.hex()}  {archive.name}\n':
                raise SystemExit('Release checksum mismatch')
            install(work, args.version, archive, digest, published=True)
            print(digest.hex())
            return
        source = work / 'source'
        subprocess.run(['git', 'archive', '-o', work / 'head.tar', 'HEAD'], cwd=ROOT, check=True)
        with tarfile.open(work / 'head.tar') as tar:
            tar.extractall(source, filter='data')
        prepare(source, args.version)
        archive, digest = package(source, args.version, args.output_dir or work)
        if not args.output_dir:
            _, second = package(source, args.version, work / 'second')
            if digest != second:
                raise SystemExit('Archive is not reproducible')
            install(work, args.version, archive, digest)
        print(digest.hex())


if __name__ == '__main__':
    main()
