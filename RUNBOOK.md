# Benchmark runbook

## Environment

Follow [README.md](README.md#setup) to install dependencies and, optionally, the local plugin.

- Python 3.12; Java 17 or 21 for Spark; Rust is needed only to build the optional plugin.
- CPU: Polars 2.2.0 with native Iceberg planning. GPU: Polars 1.44.2 / cudf-polars 26.10.2.
  [RAPIDS requires Polars <1.45](https://pypi.org/pypi/cudf-polars-cu12/26.10.2/json); do not force it onto Polars 2.
- Both groups use DuckDB 2.0.0, pandas 3.1.1, PyArrow 26.0.1 and PySpark 4.3.0. Syncing one group replaces the other.
- The plugin notebook needs an explicit wheel install after syncing; benchmarks do not use it.
  One wheel serves both groups; verify its FFI compatibility on both versions.
- Download missing datasets with `download_datasets.sh`, then run `00_preprocess.py` for initial preparation.
  Existing prepared Float32 e-commerce Parquet can be reused unchanged.
  The October e-commerce outputs share one streaming CSV scan.

## Run benchmarks

```shell
python3 run_benchmark.py
```

The runner uses locked dependencies, runs CPU comparisons on Polars 2.2.0, switches to
the GPU environment, then repeats e-commerce and NYC CPU baselines on Polars 1.44.2 and
runs GPU cases before generating `BENCHMARKS.html`. Setup failures abort immediately. Failed benchmark cases
do not stop later cases or report generation, but the runner exits 1 if any case failed.
A report-generation failure retains its own nonzero exit status.

The standard-library runner keeps one live dashboard on a capable terminal: current phase,
workload and exact command, a completion bar/percentage, an activity spinner,
passed/failed/interrupted counts, active/total elapsed time, and recent outcomes.
Active, total and completed-operation durations show `HH:MM:SS.mmm` plus explicit milliseconds.
These are operation/suite wall clocks, not per-attempt query measurements; recorded JSONL
timing fields and timer scopes are unchanged.

Aligned fields and blank lines separate progress, timers, commands and recent outcomes.
Command continuations are indented; extra spacing collapses on short terminals.
The live display refreshes about ten times per second. Percentages count completed runner
operations, not rows or internal query progress. Failed-operation logs retain their phase and
command. Child output is captured while updating the display. Plain output uses the same
millisecond durations and spaced operation/summary blocks without terminal-control sequences.
Status colors honor `NO_COLOR`; redirected stdout and `TERM=dumb` use plain streaming output.
Force that mode to see all library output, including successful-operation warnings:

```shell
python3 run_benchmark.py --plain
```

Ctrl+C stops the active process group, including surviving descendants, and exits 130.
SIGTERM cleans up with status 143. Neither starts later cases or generates a report; already
recorded measurements remain intact. Terminal state is restored on completion, failure or interruption.
The shell runner has been replaced; `python3 run_benchmark.py --help` describes the CLI.

One invocation has a `suite_id` and start timestamp shared by the whole matrix. Each
configuration has its own `batch_id`. `BENCHMARK_SUITE_ID` can set the full-run identity;
the runner ignores inherited `BENCHMARK_BATCH_ID` values. Standalone configuration CLIs
create a single-configuration suite and still accept `BENCHMARK_BATCH_ID`.

Each configuration uses one process: one measured **cold** attempt, one unrecorded warm-up,
then five measured **warm** attempts. A failure stops further attempts for that configuration;
failed warm-ups are recorded too. Override the defaults for the matrix:

```shell
BENCHMARK_WARMUPS=0 BENCHMARK_REPETITIONS=3 python3 run_benchmark.py
```

Individual CLIs accept `--warmups N` (≥0) and `--repetitions N` (≥1).
Missing or blank e-commerce `--file_path` arguments exit with usage status 2 without recording.

Select datasets, queries and execution devices without changing the fixed case ordering:

```shell
python3 run_benchmark.py --dataset nyc-green --query date-window --device cpu
python3 run_benchmark.py --dataset nyc-green --query filtered date-window --device gpu --profile-memory
```

`--dataset` and `--query` accept multiple values; omitted selectors retain the full matrix.
E-commerce has only `simple`. An empty selection exits 2 before synchronizing environments.
Only required setup phases run, and reporting uses the last selected environment.
`--device cpu` includes both Polars CPU versions, so it still installs the GPU-compatible
dependency group for the 1.44.2 CPU baselines. `--device gpu` runs only GPU operations,
without CPU baselines; use `--device all` for same-suite CPU/GPU comparisons.

- pandas reads CSV only through `--file_path`; there is no `--file_type` selector.
- Eager Polars is in-memory. Lazy CSV/Parquet runs select in-memory and streaming separately.
- NYC CPU engines and GPU executors are explicit. The CLI defaults to `--engine in-memory`;
  eager + streaming is rejected. Polars 2's streaming default does not change these selections.
- DuckDB executes native SQL with one connection reused across cold/warm attempts; its optimizer
  selects execution strategies. It is recorded as `CPU / native`, not as a Polars streaming mode.
- GPU queries use `raise_on_fail=True`: unsupported work is an error, not an unnoticed CPU fallback.
  In-memory runs can exhaust RAM/VRAM on yellow; failures remain part of the results.
- Every library must perform the same work. NYC `simple` and `complex` retain both zone joins,
  even when joined columns are unused: inner joins can remove rows. `filtered` and
  `date-window` have no joins and need only the trip Parquet file. E-commerce price inputs use Float32.
- All timed sinks request Snappy; pandas omits its index. Spark coalesces only the small
  e-commerce aggregate to one writer, not NYC results.
- Native aggregate precision is retained: Float32 inputs do not imply identical accumulator
  or output types. The recorded output schema exposes those differences.
- Compare CPU 1.44.2 against GPU 1.44.2 to isolate GPU acceleration, and CPU 1.44.2 against
  CPU 2.2.0 to measure the version change. CPU 2.2.0 versus GPU 1.44.2 changes both variables.
  Apply workload changes consistently across libraries.
- E-commerce groups by `product_id`, computes median `price` and retains medians above 500.
  Eager Polars and pandas read only `product_id` and `price`. Collect fresh suites rather
  than comparing with older e-commerce timings that included unused column reads or
  timestamp conversions.

Individual runs:

```shell
.venv/bin/python polars_evaluation.py --file_path data/2019-Oct.parquet --file_type parquet --mode lazy --engine in-memory
.venv/bin/python polars_evaluation.py --file_path data/2019-Oct.parquet --file_type parquet --mode lazy --engine streaming
.venv/bin/python polars_evaluation.py --dataset_type nyc-green --engine streaming --execution_query complex
.venv/bin/python polars_evaluation.py --dataset_type nyc-yellow --engine streaming --execution_query simple --gpu_engine True
```

### Filtered pickup aggregates

The matrix now includes `--execution_query filtered` for both NYC datasets in Polars CPU
2.2.0, same-version CPU 1.44.2/GPU comparisons, DuckDB and Spark. Existing `simple` and
`complex` workloads are unchanged.

This query keeps trips with `trip_distance > 0 AND fare_amount > 0`, groups by `PULocationID`,
and computes trip count, total revenue, average fare, distance and tip. It sorts pickup IDs
ascending with nulls first and writes the usual Snappy Parquet output. Null distance/fare
rows fail the predicate; null tips are excluded from the tip mean, not the trip count.
Unknown and null pickup IDs remain groups because there is no zone join.

This adds a scan/filter workload with a small grouping key space, rather than another
distance-based grouping with two joins. It exercises projection, native filtering and
aggregation; it does not guarantee row-group pruning or a particular filter selectivity.
Timings still include the read, compute and write. The distinct `filtered` query identity
keeps these results separate from historical workloads, and input snapshots omit the unused
zone lookup. Native aggregate precision remains unchanged.

```shell
.venv/bin/python polars_evaluation.py --dataset_type nyc-green --engine streaming --execution_query filtered
.venv/bin/python duckdb_evaluation.py --dataset_type nyc-green --execution_query filtered
.venv/bin/python pyspark_evaluation.py --dataset_type nyc-green --execution_query filtered
```

Select the GPU group before a standalone GPU run. Use `--no-dev` for benchmark-only installs;
the full runner adds development dependencies after timing to generate the report.

### Date-window pickup aggregates

`--execution_query date-window` adds the fixed half-open pickup window
`2019-10-01 00:00:00 <= tpep_pickup_datetime < 2019-10-02 00:00:00` to `filtered`.
Prepared timestamps are timezone-naive. Null timestamps are excluded; the grouping,
positive-distance/fare predicates, native aggregates and Snappy output are otherwise unchanged.
All NYC engines/executors and both taxi colors use the same window.

Each measured attempt records actual `selectivity`: `input_rows` from Parquet footers,
`matched_rows` from the independent reference's trip counts, and `fraction`, plus the
window bounds. An empty input has a null fraction; a nonempty input with no matches has
fraction zero. This measures qualifying rows, not physical row groups skipped by an optimizer.

### DuckDB SQL comparisons

[duckdb_evaluation.py](duckdb_evaluation.py) contains the SQL queries; no DataFrame conversion
or preloaded in-memory tables are included in its timed path:

- E-commerce reads CSV with explicit column types (`price FLOAT`, `product_id INTEGER`) or reads
  the prepared Parquet directly, groups by product, and filters `median(price) AS sum_price > 500`.
- NYC `simple` and `complex` retain pickup and dropoff inner joins to the zone lookup. Simple
  groups by trip distance; complex adds dropoff zone/borough and pickup borough. `filtered`
  instead filters positive distances/fares and groups by pickup ID without a lookup; `date-window`
  adds the pickup-day predicate above. All compute
  trip count, total revenue and fare/distance/tip means, sorted by grouping keys with nulls first.
- Native aggregate precision is retained. Each attempt writes `data/out/duckdb.parquet` with
  Snappy; a later attempt overwrites that file. The runner includes all three e-commerce inputs
  and simple/complex/filtered/date-window queries for both taxi colors, once in the CPU phase.

```shell
.venv/bin/python duckdb_evaluation.py --file_path data/2019-Oct.csv
.venv/bin/python duckdb_evaluation.py --file_path data/2019-Oct.parquet --file_type parquet
.venv/bin/python duckdb_evaluation.py --dataset_type nyc-green --execution_query complex
.venv/bin/python duckdb_evaluation.py --dataset_type nyc-yellow --execution_query simple
```

### Polars streaming join under a memory budget

Use the locked CPU environment to measure an inner join between two generated Parquet inputs.
About half of the keys match. The script checks the match count and checksum after timing the query.

```shell
TMPDIR="$PWD" POLARS_MAX_THREADS=2 uv run --locked --no-dev --group cpu_polars \
  python benchmark_polars_join.py --memory-mb 1
TMPDIR="$PWD" POLARS_MAX_THREADS=2 uv run --locked --no-dev --group cpu_polars \
  python benchmark_polars_join.py --memory-mb 128
```

The default is 500,000 rows per input. Use `--rows` to change the scale. Both commands use
the streaming engine. The budget is Polars' spill threshold in decimal MB, not an RSS limit.
Set `TMPDIR` to a disk-backed directory to measure disk spill instead of spilling to a RAM filesystem.
Each run reports the query time and whether Polars wrote spill files. The timer includes
Parquet reads, the join, and checksum computation, but not input generation or result validation.
A mismatch exits nonzero.
This benchmark does not run in the main matrix or append to `benchmarks.jsonl`.

## Results and charts

`benchmarks.jsonl` is append-only: each measured attempt records library/backend versions,
suite, phase, configuration batch, repetition counts, query/total seconds, timer scopes and
any execution error. Execution failures have null durations, never zero-time bars; a killed process
may exit before recording. Validation failures retain measured timings with an explicit validation outcome.

- Query time covers read/compute/write, including engine first-use work when it occurs there.
  Cold totals add library/session startup, excluding interpreter launch; warm totals cover
  only that attempt. Metadata probes and JSON serialization are outside these timers.
- “Cold” means a fresh process, not a flushed filesystem cache. The cache policy is recorded.
- Provenance includes source revision/dirty status, primary input format, input paths/sizes/mtimes
  (not content hashes), CPU/thread/OS limits, Spark's configured memory plus actual JVM heap,
  and DuckDB's actual thread count, memory limit and spill directory. DuckDB uses its native defaults.
- New Linux records include a hashed host identity, CPU model and physical RAM. NVIDIA
  inventory adds GPU UUIDs, models, memory and driver versions when `nvidia-smi` is available.
  These probes run outside the timers. Failures remain metadata errors, not failed attempts.
- Output Parquet footers supply actual file counts, rows, schema and codecs. A GPU fixture
  produced mixed Snappy/uncompressed chunks despite requesting Snappy; metadata preserves
  actual encoding rather than assuming every chunk is compressed. Probe errors are explicit.

Regenerate the report with development dependencies in your selected environment:

```shell
.venv/bin/python plot_benchmarks.py
# Optional paths:
.venv/bin/python plot_benchmarks.py --input benchmarks.jsonl --output BENCHMARKS.html
```

The standalone HTML opens the latest suite by start time, not JSONL append order. Dataset,
query and phase filters hide each table and its chart together. History lists older suites
and an explicit unassigned scope for records without suite identity. Legacy attempts have
their own view. Existing records are not relabelled or rewritten.

Tables retain successful/expected samples, medians and min–max within each configuration
batch. Visible batch IDs and UTC dates distinguish repeated configurations. Full IDs,
metadata and individual attempts remain in Measurement details; raw measurements stay
in JSONL. Failed or incomplete groups have no chart bar.

Each section has a baseline selector. Speedup divides the baseline median by the candidate
median, using total seconds for cold measurements and query seconds for warm measurements.
Values above 1× mean the candidate is faster. Both results must be complete, positive and independently
validated against the same reference, with matching profiling mode, workload, phase, timer scope,
cache policy, input snapshots and known hardware. GPU comparisons also require matching GPU inventories.
Unknown/different metadata, unverified or incorrect results, execution failures and zero times remain
visible with an explanation instead of a ratio. Every attempt in a phase must pass validation.
Input snapshots compare paths, sizes and modification times, not file contents; resource
budgets remain the libraries' recorded settings rather than an enforced common limit.

The generator embeds `benchmark_report.js` in the HTML. The report needs no server,
external assets or network connection. Without JavaScript, all sections remain readable.

The first 28 records originate from
[`00aa8e9`](https://github.com/MihaiA24/polars-pill/commit/00aa8e90e4324f9f8469dcd0e4061617bfdc0b0f);
their pinned versions are confirmed and timestamps unknown. Three proven eager-engine
label mistakes are corrected with `original_engine` provenance; ambiguous query labels remain.
Records without phase/batch metadata remain separate legacy attempts, not new warm samples.
The original hardware description was Ryzen 9900X, 32 GB RAM + 32 GB swap and RTX 5070 Ti 16 GB;
that full inventory is not captured per record.

### Independent result validation

After each measured cold/warm attempt, `benchmark_validation.py` compares actual output rows
against an independent DuckDB SQL reference. A short-lived subprocess keeps reference data
and libraries out of the measured process; its per-batch temporary Parquet cache is removed
on exit. Successful unrecorded warm-ups are not validated. Reference generation and comparisons
are outside query/startup/total timers, but can warm OS input/output caches between attempts;
the recorded cache policy makes this explicit.

All e-commerce and NYC workloads are covered. The primary input format comes from the actual
reader choice, not its filename. Validation ignores row order and integer widths, requires exact
grouping keys/counts/multiplicity, and does not allow lossy integer-to-float key coercion.
Finite Float32 aggregates use `rtol=1e-4, atol=1e-5`; Float64 uses `rtol=1e-9, atol=1e-9`.
Nulls, NaNs and infinities match only like-for-like. Native semantic differences, such as
all-null sums, are reported rather than silently normalized.

`validation.status` is `passed`, `mismatch`, `error` or `unchecked`. A mismatch or validation
error stops that configuration and exits nonzero without erasing its measured execution times;
the execution `error` remains separate. Missing historical validation, or synthetic calls without
sufficient workload metadata, are unchecked and cannot receive speedups. Reports aggregate
validation over every attempt, retain raw details and show concrete unavailable reasons.

### Optional memory profiling

Pass `--profile-memory` to the runner or any standalone benchmark CLI, or set
`BENCHMARK_PROFILE_MEMORY=1`. It is off by default; set the environment value to `0` to disable it.
`benchmark_profiling.py` records `memory_profile` with sampled peaks, sample counts, cadence,
scope and probe errors:

- RSS sums the live Linux process tree, including Spark JVM descendants, with an entry RSS
  baseline immediately before execution. Shared pages may be double-counted.
- GPU memory sums visible compute-process allocations for those PIDs across devices, not
  unrelated whole-device usage. PID identities are checked against reuse.
- RSS pauses default to 50 ms; GPU pauses are at least 500 ms. Probe runtime adds to these
  intervals, so short-lived allocations can be missed. These are sampled peaks, not exact
  allocation high-water marks.
- Sampler start/stop overhead is outside the timers; sampling overlaps execution and can
  perturb timings. Profiled and unprofiled runs are never assigned a speedup against each other.
- Missing `/proc` access, unavailable NVIDIA tooling or probe failures yield explicit errors/nulls,
  not zero usage or failed benchmark execution. Disabled profiling performs no probes.

The report shows actual selectivity, validation and maximum observed RAM/GPU peaks per phase,
with MiB/byte units and unavailable states. Per-attempt measurements remain in the details/JSONL.

## Notebooks and cloud

- `Polars_API.ipynb` and `Polars_Plugins.ipynb` use the CPU group; `Polars_GPU_*` use the GPU group.
  Stored notebook outputs are historical. Graph rendering needs Graphviz `dot`.
- Notebook GPU operator profiling is available only on the 1.x in-memory executor. Stop `DefaultSingletonEngine`
  before an explicit `DaskEngine`; distributed sinks require directories. After an OOM, rerun
  the setup cells identified by the notebook. Colab installs its own pinned environment.
  Each GPU notebook defines its shared taxi query builder in setup and calls it inside the
  timed cells, so plan construction remains part of the timing.
- Spark 4.3 warns about pandas ≥3 interop. The benchmarks use native Spark DataFrames and measure
  pandas separately; they do not use Spark↔pandas conversion APIs.
- Cloud monitoring uploads local-query metrics and requires authentication/default-workspace access.
  SDK 0.12 needs Polars 2.0, so keep it outside the benchmark environment:

```shell
uv venv /tmp/polars-cloud-demo
uv pip install --python /tmp/polars-cloud-demo/bin/python "polars-cloud==0.12.0"
/tmp/polars-cloud-demo/bin/python cloud_monitoring_demo.py
```

## Checks

Root checks use temporary fixtures, not production datasets; GPU cases are opt-in. Java 21 is installed
in CI so Spark coverage cannot silently skip; local Spark cases skip if Java is absent:

```shell
.venv/bin/python -m unittest discover -s tests -v
node --check benchmark_report.js
```

On the GPU device, select the GPU dependency group and explicitly enable the date-window
executor fixtures (strict GPU execution, no CPU fallback):

```shell
BENCHMARK_TEST_GPU=1 .venv/bin/python -m unittest discover -s tests -p test_date_window_benchmark.py -v
```

The [benchmark CI workflow](.github/workflows/benchmark_checks.yml) uses Python 3.12, the
CPU group and lightweight `checks` dependencies (Matplotlib/Ruff, without notebooks).
Both Polars 2.2.0 and GPU-compatible 1.44.2 run the complete CPU fixture suite without CUDA.
Each job installs `uv.lock` with `--locked`, then selects its exact Polars runtime while
leaving the other locked dependencies unchanged. The optional plugin is installed separately.
DuckDB CLI fixtures cover Float32-sensitive medians, join filtering/multiplicity, null-first
ordering, Snappy output and failure recording in both jobs. Shared CLI fixtures also verify
`filtered` and `date-window` results across both Polars CPU engines, DuckDB and Spark: invalid-row
exclusion, timestamp boundaries, null-tip means, and null/unknown pickup groups without a zone lookup.
Additional regressions cover incorrect results, exact numeric keys, extension-independent input
formats, validation/timer isolation, selector behavior, process-tree sampling and report trust gates.
Root and plugin checks use the same pinned Ruff version.
Root Ruff checks discover Python files automatically, including validation and profiling modules.
Notebook cells are excluded; `polars_sha/` remains covered by the separate plugin checks.
CI also checks the report interaction script's syntax with Node.

The [plugin workflow](.github/workflows/plugin_checks.yml) runs read-only formatting/lint/type
checks once and tests seven Python/Polars pairs. Use the
[plugin development commands](polars_sha/README.md#development) to reproduce those checks
and build wheels for local demos. CI does not publish to PyPI or upload release artifacts;
tag pushes do not trigger the plugin workflow. Actions are SHA-pinned to verified releases,
and stale PR runs are cancelled. Hosted CI does not run full-data or GPU performance benchmarks.

Check the rebuilt plugin on both supported Polars versions (replace `2.2.0` with `1.44.2`):

```shell
uv run --no-project --python .venv/bin/python --with pytest --with polars==2.2.0 \
  --with ./polars_sha/target/wheels/polars_sha-0.1.0-cp39-abi3-manylinux_2_34_x86_64.whl \
  python -I -m pytest polars_sha/tests -q
```

