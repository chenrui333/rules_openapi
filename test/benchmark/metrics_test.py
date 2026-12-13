"""Exercise profile accounting without running Bazel."""

import gzip
import json
from pathlib import Path
import tempfile
import unittest

from metrics import action_metrics, build_metrics, spawns


class MetricsTest(unittest.TestCase):
    def test_expanded_log(self):
        records = spawns('''{
          "mnemonic": "OpenApiGenerate", "commandArgs": ["}{"],
          "metrics": {"totalTime": "1.250s", "measuredMemoryPeakBytes": "8192"}
        }{"mnemonic": "OpenApiArchive", "metrics": {"totalTime": "0.052s"}}
        {"mnemonic": "OpenApiGenerate", "metrics": {"totalTime": "0.750s"}}
        {"mnemonic": "OpenApiArchive", "metrics": {"totalTime": "0.030s"}}''')
        result = action_metrics(records, 2)
        self.assertEqual(result['OpenApiGenerate_ms'], {'median': 1000, 'p95': 1250})
        self.assertEqual(result['OpenApiArchive_ms']['median'], 41)
        self.assertEqual(result['OpenApiGenerate_peak_bytes'], 8192)
        self.assertEqual(action_metrics(spawns(''), 0)['spawns'], {})

    def test_remote_requires_both_hits(self):
        generate = {'mnemonic': 'OpenApiGenerate', 'runner': 'remote cache hit', 'cacheHit': True}
        archive = dict(generate, mnemonic='OpenApiArchive')
        self.assertEqual(action_metrics([generate, archive], 1, remote=True)['remote_hits'],
                         {'OpenApiGenerate': 1, 'OpenApiArchive': 1})
        for other in [[], [dict(archive, runner='disk cache hit')],
                      [dict(archive, runner='linux-sandbox', cacheHit=False)]]:
            with self.assertRaises(ValueError):
                action_metrics([generate, *other], 1, remote=True)

    def test_overlapping_phases(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = Path(tmp) / 'events'
            events.write_text('{}\n' + json.dumps({'buildMetrics': {
                'packageMetrics': {'packagesLoaded': '2'}, 'actionSummary': {'actionsExecuted': '3'},
                'timingMetrics': {'analysisPhaseTimeInMs': '10', 'executionPhaseTimeInMs': '18',
                                  'wallTimeInMs': '23'},
            }}))
            profile = Path(tmp) / 'profile.gz'
            with gzip.open(profile, 'wt') as stream:
                json.dump({'traceEvents': [{'cat': 'package creation', 'dur': 2300},
                                           {'cat': 'package creation', 'dur': 1200},
                                           {'cat': 'action processing', 'dur': 5000}]}, stream)
            result = build_metrics(profile, events)
        self.assertEqual(result['package_creation_ms'], 3.5)
        self.assertEqual((result['analysis_ms'], result['execution_ms'], result['bazel_ms']), (10, 18, 23))


if __name__ == '__main__':
    unittest.main()
