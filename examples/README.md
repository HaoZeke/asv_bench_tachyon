# Example ASV suite for asv_bench_tachyon

Minimal project that exercises the `sample_*` metric plugin.

## Layout

```text
examples/
  asv.conf.json          # matrix installs asv_bench_tachyon
  benchmarks/
    __init__.py
    sample_suite.py      # sample_hot_loop + sample_wall_sleep
```

## Run

From this directory (needs Python >= 3.15 and `asv`):

```bash
pip install asv 'asv_bench_tachyon'
# or matrix-only: leave install to asv virtualenv from asv.conf.json

asv machine --yes   # once per host
asv run --bench sample_
asv show
```

For an editable checkout of this repo, change the matrix entry to a relative
path, e.g. `"pip+asv_bench_tachyon": ["../"]` when `asv` is invoked from
`examples/`.

## What to expect

- `SampleSuite.sample_hot_loop` — CPU-mode sampling of a pure Python loop
- `SampleSuite.sample_wall_sleep` — wall-mode sampling with a short sleep

Each stores one float (estimated seconds per call) in the ASV results tree.
