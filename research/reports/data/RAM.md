# Descriptor index for VINNet 1.8

The inference worker can use a read-only SQLite database for six tables
(train, refresh, stack, fuel, cc and year). Each has a 256-key LRU cache.
Counts retain insertion order to preserve tie breaks. The current year
ranker skips construction of the superseded year estimator.

On a trusted build host with the research environment, run the following
before [Docker staging](DOCKER.md).

```sh
python -m research.runtime_index
python -m research.stage_runtime
```

The build still needs RAM to generate the original tables. Keep the additional
337 MiB file private alongside the inputs. Build in a stable checkout without
concurrent artifact updates. The builder replaces the index after successful
completion. If interrupted, move the leftover descriptor-v1.tmp and its journal
aside before retrying. Refresh staging as described in the Docker guide.
The service checks the fingerprint of all 37 files at startup. A mismatch
requires a rebuild. Without the index, it constructs tables in memory.
Use trusted inputs only. The fingerprint checks compatibility, not provenance.

For comparison run two local services on different ports, then run
`python -m research.compare_runtime 3020 3032` in the original research
checkout with the private v07 test set. The script compares 500 sampled UA
prefixes and 100 synthetic US requests for one descriptor. It excludes elapsed
time and single-use feedback tokens. Run on test instances since requests can
evict outstanding tokens. No feedback is submitted.

## Local Docker comparison

Baseline 8c456e1 and indexed build, same host and artifacts. One sequential
pass per container. The baseline was already warm and the indexed container
had just become healthy. Timings are indicative, not a load test.

| Metric | Baseline | Indexed |
|---|---:|---:|
| Startup process peak RSS, KiB | 2179716 | 772104 |
| Process RSS after replay, KiB | 1981860 | 763672 |
| Ready, seconds | 24.62 | 5.17 |
| UA median HTTP, ms | 3.11 | 4.25 |
| UA p95 HTTP, ms | 5.39 | 6.67 |

All 600 responses matched after the two exclusions. This checks regression
on this sample, not prediction accuracy. Linux process RSS excludes the
separate filesystem cache budget. Measure total memory under concurrency
before selecting a server size.
