"""Benchmark the Java source-generation rules with Python 3.11+, Bazelisk and a local JDK.

    python3 test/benchmark/run.py --baseline aca638f --clients 1 24 100 250 --jobs 4

Cold means new client targets, not a new server or empty repository cache. Each
revision gets its own temporary workspace and warmed Bazel server. Repeat with
other --jobs values to study contention. Timings include profiling overhead.
summary.jsonl reports package creation work (not elapsed loading), overlapping
analysis/execution wall times and the server tree's sampled total RSS (shared
pages can count more than once). environment.json includes three fresh JVM and
CLI version probes; these are startup proxies, not part of the timed builds.
Pass --remote-cache with a trusted, credential-free writable cache URL to upload
the shared-schema rebuild and verify a read-only replay after a local clean.
"""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, wait
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

from metrics import action_metrics, build_metrics, spawns

ROOT = Path(__file__).resolve().parents[2]
CONSUMER = ROOT / 'test/consumer'


def fixture(package, size):
    package.mkdir()
    spec = (CONSUMER / 'api.json').read_text()
    shutil.copyfile(CONSUMER / 'widget.yaml', package / 'widget.yaml')
    shutil.copytree(CONSUMER / 'schemas', package / 'schemas')
    with (package / 'BUILD.bazel').open('w') as build:
        print('load("//openapi:openapi.bzl", "openapi_gen")', file=build)
        for i in range(size):
            (package / f'{i}.json').write_text(spec.replace('getWidget', f'getWidget{i}'))
            print(f'''
openapi_gen(
    name = "client{i}",
    codegen_cli = "@openapi_{5 if i % 2 else 7}//file",
    spec = "{i}.json",
    spec_refs = ["widget.yaml", "schemas/Owner.yaml"],
    language = "java",
)''', file=build)


def rss_kib(server):
    # Sample just this Bazel server and its descendants, including sandboxed JVMs.
    children = defaultdict(list)
    rss = {}
    for line in subprocess.check_output(['ps', '-axo', 'pid=,ppid=,rss='], text=True).splitlines():
        pid, parent, rss_value = map(int, line.split())
        children[parent].append(pid)
        rss[pid] = rss_value
    pids = [server]
    for pid in pids:
        pids.extend(children[pid])
    return sum(rss[pid] for pid in pids)


def timed(work, command):
    start = time.monotonic()
    subprocess.run(command, cwd=work, check=True, stdout=subprocess.DEVNULL)
    return round(1000 * (time.monotonic() - start), 2)


def startup(execroot, log):
    # Use the action's actual runtime and classpath. Separate version probes are
    # startup proxies, not a decomposition of generation time or part of a build.
    commands = {}
    for spawn in spawns(log.read_text()):
        if spawn['mnemonic'] == 'OpenApiGenerate':
            argv = spawn['commandArgs']
            commands['java'] = [argv[0], '-version']
            jar = Path(argv[argv.index('-cp') + 1]).name
            commands[jar] = argv[:argv.index('generate')] + ['version']
    version = subprocess.check_output(commands['java'], cwd=execroot, stderr=subprocess.STDOUT, text=True)
    samples = {name: [timed(execroot, command) for _ in range(3)] for name, command in commands.items()}
    return {'jdk': version.splitlines()[0], 'startup_ms': samples}


def measure(work, server, command, package, size, out, stage, expected, previous):
    print(f'{out.name}: {package.name} {stage}', flush=True)
    prefix = out / f'{package.name}-{stage}'
    log, events = work / 'actions.json', work / 'events.json'
    profile = prefix.with_suffix('.profile.json.gz')
    command = command + [f'--profile={profile}', '--noslim_profile',
                         '--experimental_profile_additional_tasks=CREATE_PACKAGE',
                         f'--build_event_json_file={events}', f'--execution_log_json_file={log}',
                         '--noexecution_log_sort', '--nofetch', f'//{package.name}:all']
    peak = 0
    with ThreadPoolExecutor(max_workers=1) as executor:
        build = executor.submit(timed, work, command)
        while not build.done():
            peak = max(peak, rss_kib(server))
            wait([build], timeout=.2)
        wall = build.result()

    with log.open('rb') as src, gzip.open(prefix.with_suffix('.actions.json.gz'), 'wb', compresslevel=1) as dest:
        shutil.copyfileobj(src, dest)
    remote = stage == 'remote'
    row = {'case': package.name, 'clients': size, 'stage': stage, 'wall_ms': wall,
           'sampled_peak_rss_kib': peak, **build_metrics(profile, events),
           **action_metrics(spawns(log.read_text()), expected, remote)}
    jars = [work / 'bazel-bin' / package.name / f'client{i}_codegen.srcjar' for i in range(size)]
    hashes = []
    for jar in jars:
        with jar.open('rb') as stream:
            hashes.append(hashlib.file_digest(stream, 'sha256').digest())
    row['srcjar_bytes'] = sum(jar.stat().st_size for jar in jars)
    row['srcjar_digest'] = hashlib.sha256(b''.join(hashes)).hexdigest()
    if previous is not None:
        changed = [i for i in range(size) if hashes[i] != previous[i]]
        if changed != list(range(0 if remote else expected)):
            raise ValueError(f'Unexpected changed clients in {stage}: {changed}')
    line = json.dumps(row)
    with (out / 'summary.jsonl').open('a') as stream:
        print(line, file=stream)
    print(line, flush=True)
    return hashes


def benchmark(work, out, revision, args):
    out.mkdir()
    work.mkdir()
    sha = subprocess.check_output(['git', 'rev-parse', '--verify', '--end-of-options',
                                   (revision or 'HEAD') + '^{commit}'], cwd=ROOT, text=True).strip()
    if revision:
        snapshot = subprocess.check_output(['git', 'archive', sha, 'MODULE.bazel', 'openapi'], cwd=ROOT)
        subprocess.run(['tar', '-xf', '-'], input=snapshot, cwd=work, check=True)
    else:
        shutil.copyfile(ROOT / 'MODULE.bazel', work / 'MODULE.bazel')
        shutil.copytree(ROOT / 'openapi', work / 'openapi')
    shutil.copyfile(ROOT / '.bazelversion', work / '.bazelversion')
    fixture(work / 'primer', min(2, max(args.clients)))
    bazel = ['bazel', '--ignore_all_rc_files', f'--output_user_root={work.parent / "state"}']
    command = bazel + ['build', '--disk_cache=', '--tool_java_runtime_version=local_jdk',
                       f'--jobs={args.jobs}', f'--local_resources=cpu={args.jobs}',
                       '--noshow_progress', '--show_result=0', '--output_filter=^$']
    try:
        # Seed the shared archive compiler as well: the cached replay uses a clean output base.
        prime = ['--remote_cache=' + args.remote_cache, '--noremote_accept_cached'] if args.remote_cache else []
        subprocess.run(command + prime + ['--execution_log_json_file=primer.json', '//primer:all'], cwd=work, check=True)

        def info(key):
            return subprocess.check_output(bazel + ['info', key], text=True, cwd=work).strip()

        server = int(info('server_pid'))
        env = {'revision': sha, 'jobs': args.jobs, 'cpus': os.cpu_count(), 'host': platform.platform(),
               'bazel': info('release'), **startup(info('execution_root'), work / 'primer.json')}
        (out / 'environment.json').write_text(json.dumps(env, indent=2) + '\n')
        print(env, flush=True)
        replay = []
        seed = []
        if args.remote_cache:
            sync = '--noexperimental_remote_cache_async' if env['bazel'].startswith('release 7.') else '--noremote_cache_async'
            seed = ['--remote_cache=' + args.remote_cache, '--noremote_accept_cached', sync]
        for run in range(args.repeat):
            for size in args.clients:
                package = work / f'clients_{size}_run_{run + 1}'
                fixture(package, size)
                inputs = (package, size, out)
                cold = measure(work, server, command, *inputs, 'cold', size, None)
                measure(work, server, command, *inputs, 'warm', 0, cold)
                spec = package / '0.json'
                spec.write_text(spec.read_text().replace('getWidget0', 'findWidget0'))
                single = measure(work, server, command, *inputs, 'single', 1, cold)
                schema = package / 'widget.yaml'
                schema.write_text(schema.read_text().replace('serial', 'revision'))
                shared = measure(work, server, command + seed, *inputs, 'shared', size, single)
                if args.remote_cache:
                    replay.append((package, size, shared))
        if replay:
            subprocess.run(bazel + ['clean'], cwd=work, check=True)
            read = command + ['--remote_cache=' + args.remote_cache, '--noremote_upload_local_results',
                              '--experimental_remote_require_cached',
                              '--remote_download_outputs=all']
            for package, size, shared in replay:
                measure(work, server, read, package, size, out, 'remote', size, shared)
    finally:
        subprocess.run(bazel + ['clean', '--expunge'], cwd=work, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--clients', type=int, nargs='+', choices=[1, 24, 100, 250], default=[1, 24, 100, 250])
    parser.add_argument('--jobs', type=int, default=4)
    parser.add_argument('--repeat', type=int, default=1, help='samples per size, using fresh client packages')
    parser.add_argument('--remote-cache', help='writable cache URL without credentials')
    parser.add_argument('--baseline', help='also benchmark this local Git revision, e.g. aca638f')
    parser.add_argument('--output', type=Path, default=Path('benchmark-results'), help='new results directory')
    args = parser.parse_args()
    if args.jobs < 1 or args.repeat < 1 or len(set(args.clients)) != len(args.clients):
        parser.error('jobs and repeat must be positive; client counts must be unique')
    if args.remote_cache:
        url = urlsplit(args.remote_cache)
        if url.username is not None or url.query or url.fragment:
            parser.error('remote cache URL must not contain credentials, query or fragment')
    args.output.mkdir(parents=True)
    revisions = {'baseline': args.baseline, 'current': None} if args.baseline else {'current': None}
    for name, revision in revisions.items():
        with tempfile.TemporaryDirectory() as temp:
            benchmark(Path(temp) / 'work', args.output.resolve() / name, revision, args)


if __name__ == '__main__':
    main()
