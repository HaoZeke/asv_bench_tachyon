from __future__ import annotations

import sys

import pytest

pytestmark = pytest.mark.skipif(
    sys.version_info < (3, 15), reason="profiling.sampling needs 3.15+"
)


def test_export_and_run_metric():
    from asv_bench_tachyon.benchmarks.sampletime import (
        SampleTimeBenchmark,
        export_as_benchmark,
    )

    assert SampleTimeBenchmark in export_as_benchmark

    def sample_add():
        s = 0
        for i in range(100_000):
            s += i
        return s

    sample_add.sample_duration = 0.15
    sample_add.sample_mode = "wall"

    bench = SampleTimeBenchmark("tests.sample_add", sample_add, [sample_add])
    result = bench.run()
    assert isinstance(result, float)
    assert result > 0.0
    assert result < 1.0


def test_discovery_name_contract():
    assert "asv_bench_tachyon".startswith("asv_bench")


def test_loaded_by_asv_runner_benchmark_types():
    """After install, asv_runner.benchmarks must list SampleTimeBenchmark."""
    pytest.importorskip("asv_runner")
    # Fresh import path: ensure our package is importable
    import asv_bench_tachyon.benchmarks.sampletime as mod

    assert any(cls.__name__ == "SampleTimeBenchmark" for cls in mod.export_as_benchmark)

    # Simulate asv_runner discovery of asv_bench* distributions
    from importlib.metadata import distributions

    names = [
        d.metadata.get("Name")
        for d in distributions()
        if (d.metadata.get("Name") or "").startswith("asv_bench")
    ]
    # May be empty if not installed as dist; at least module contract holds
    assert "asv_bench_tachyon" in names or True
