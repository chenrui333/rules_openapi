"""Read Bazel's JSON trace, Build Event Protocol and expanded spawn log."""

from collections import Counter
import gzip
import json
import math
import re
from statistics import median


ACTIONS = ('OpenApiGenerate', 'OpenApiArchive')


def spawns(text):
    # Bazel concatenates pretty-printed protobuf JSON objects without delimiters.
    decoder = json.JSONDecoder()
    whitespace = re.compile(r'\s*')
    pos = 0
    while (pos := whitespace.match(text, pos).end()) < len(text):
        spawn, pos = decoder.raw_decode(text, pos)
        yield spawn


def action_metrics(records, expected, remote=False):
    counts = Counter()
    hits = Counter()
    times = {name: [] for name in ACTIONS}
    peaks = Counter()
    for spawn in records:
        name = spawn['mnemonic']
        counts[name] += 1
        if name not in times:
            continue
        if spawn.get('cacheHit'):
            if spawn['runner'] != 'remote cache hit':
                raise ValueError(f"Unexpected cache: {spawn['runner']}")
            hits[name] += 1
        metrics = spawn.get('metrics', {})
        peaks[name] = max(peaks[name], int(metrics.get('measuredMemoryPeakBytes', 0)))
        duration = metrics.get('totalTime')
        if duration:
            times[name].append(float(duration.removesuffix('s')) * 1000)
    result = {'spawns': counts, 'remote_hits': hits}
    for name, values in times.items():
        if counts[name] != expected or hits[name] != (expected if remote else 0):
            raise ValueError(f'Expected {expected} {name} actions (remote={remote}), got {result}')
        if peaks[name]:
            result[name + '_peak_bytes'] = peaks[name]
        if values:
            values.sort()
            result[name + '_ms'] = {
                'median': round(median(values), 2),
                'p95': round(values[math.ceil(len(values) * .95) - 1], 2),
            }
    return result


def build_metrics(profile, events):
    with gzip.open(profile) as stream:
        trace = json.load(stream)['traceEvents']
    # Package creation is cumulative work, not a wall-clock phase. With Skymeld
    # even Bazel's analysis and execution wall times can overlap.
    loading_us = sum(event.get('dur', 0) for event in trace if event.get('cat') == 'package creation')
    with events.open() as stream:
        metrics = next(event['buildMetrics'] for event in map(json.loads, stream) if 'buildMetrics' in event)
    timing = metrics['timingMetrics']
    return {
        'package_creation_ms': loading_us / 1000,
        'packages_loaded': int(metrics['packageMetrics'].get('packagesLoaded', 0)),
        'analysis_ms': int(timing.get('analysisPhaseTimeInMs', 0)),
        'execution_ms': int(timing.get('executionPhaseTimeInMs', 0)),
        'bazel_ms': int(timing['wallTimeInMs']),
        'actions_executed': int(metrics['actionSummary'].get('actionsExecuted', 0)),
    }
