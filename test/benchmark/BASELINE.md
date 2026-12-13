# Maintenance baseline: e634978

[Paired GitHub Actions run](https://github.com/chenrui333/rules_openapi/actions/runs/49163805599) · [Stage metrics and archive digests](e634978.jsonl)

Bazel 9.3.3, Linux x86-64, JDK 17.0.21.1, four CPUs and four jobs. One sample per size and revision; compare revisions on the same runner, not absolute times across machines. Cold means new targets on a primed server. Package creation work and analysis/execution times can overlap. RSS samples include the server's process tree and can double-count shared pages.

| Clients | Cold (s) | Warm (s) | Single edit (s) | Shared edit (s) | Cold RSS (MiB) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1.81 | 0.18 | 1.41 | 1.34 | 538 |
| 24 | 19.11 | 0.23 | 1.47 | 18.11 | 913 |
| 100 | 95.70 | 0.39 | 1.92 | 93.45 | 1037 |
| 250 | 169.89 | 0.41 | 1.39 | 175.83 | 969 |

All 16 stage digests matched `aca638f`. No warm generation or packaging ran. A single edit rebuilt one client; a shared edit rebuilt all dependents. These are observations, not timing thresholds.

## When to run

- **Routine PRs:** use the existing checks. Changes to the benchmark itself run the one-client smoke case.
- **Before a release, or after generator, packaging, toolchain, dependency graph or cache-key changes:** dispatch `benchmark.yml` with `[1,24,100,250]`, baseline `e634978`, four jobs. Recheck unexpected timing changes with three samples. Investigate changed action counts or archive digests before accepting a new baseline.
- **Remote execution:** dispatch `remote.yml` before release, on execution platform, JDK, sandbox or remote-cache changes, and when a local build disagrees with CI. Both jobs must pass: no local fallback during generation and a cache-only replay on a second runner. [Baseline proof](https://github.com/chenrui333/rules_openapi/actions/runs/49163802553).

For a local comparison run `python3 test/benchmark/run.py --baseline e634978 --clients 1 24 100 250 --jobs 4`. Add `--remote-cache URL` only with an isolated writable test cache. The hosted timing baseline did not use a remote cache.
