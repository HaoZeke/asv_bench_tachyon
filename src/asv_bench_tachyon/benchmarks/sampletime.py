# SPDX-License-Identifier: MIT
"""ASV benchmark type: estimated time from Tachyon stack samples.

Package name must start with ``asv_bench`` so asv_runner loads it (same
contract as asv_bench_memray).

::

    def sample_hot_path(self):
        ...

    sample_hot_path.sample_mode = "cpu"       # wall | cpu | gil
    sample_hot_path.sample_duration = 0.25    # seconds
    sample_hot_path.sample_interval_usec = 1000
"""

from __future__ import annotations

import os
import re
import threading
import time

from asv_runner.benchmarks._base import Benchmark, _get_first_attr
from asv_runner.benchmarks._exceptions import NotRequired

try:
    from profiling.sampling.constants import (
        PROFILING_MODE_CPU,
        PROFILING_MODE_GIL,
        PROFILING_MODE_WALL,
    )
    from profiling.sampling.pstats_collector import PstatsCollector
    from profiling.sampling.sample import sample as tachyon_sample
except ImportError as exc:  # pragma: no cover
    raise NotRequired(
        "SampleTimeBenchmark requires Python 3.15+ with profiling.sampling"
    ) from exc


_MODE = {
    "wall": PROFILING_MODE_WALL,
    "cpu": PROFILING_MODE_CPU,
    "gil": PROFILING_MODE_GIL,
}


class SampleTimeBenchmark(Benchmark):
    """Estimated self-time from Tachyon samples (seconds per call)."""

    name_regex = re.compile(r"^(Sample[A-Z_].+)|(sample_.+)$")

    def __init__(self, name, func, attr_sources):
        Benchmark.__init__(self, name, func, attr_sources)
        self.type = "time"
        self.unit = "seconds"
        self.sample_mode = _get_first_attr(attr_sources, "sample_mode", "wall")
        self.sample_duration = float(
            _get_first_attr(attr_sources, "sample_duration", 0.25)
        )
        self.sample_interval_usec = int(
            _get_first_attr(attr_sources, "sample_interval_usec", 1000)
        )

    def run(self, *param):
        mode_key = str(self.sample_mode).lower()
        if mode_key not in _MODE:
            raise ValueError(
                f"sample_mode must be one of {sorted(_MODE)}, got {self.sample_mode!r}"
            )
        mode = _MODE[mode_key]
        duration = max(0.05, float(self.sample_duration))
        interval_usec = max(100, int(self.sample_interval_usec))
        interval_s = interval_usec / 1e6

        collector = PstatsCollector(sample_interval_usec=interval_usec)
        pid = os.getpid()
        errors: list[BaseException] = []

        def _sampler() -> None:
            try:
                tachyon_sample(
                    pid,
                    collector,
                    duration_sec=duration,
                    mode=mode,
                    all_threads=False,
                )
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        thread = threading.Thread(target=_sampler, name="asv-tachyon-sample")
        thread.start()

        target = self.func.__name__
        n_calls = 0
        deadline = time.perf_counter() + duration
        try:
            while time.perf_counter() < deadline:
                self.func(*param)
                n_calls += 1
        finally:
            thread.join(timeout=duration + 2.0)

        if errors:
            raise RuntimeError(f"Tachyon sampling failed: {errors[0]!r}") from errors[0]
        if n_calls < 1:
            raise RuntimeError("benchmark function did not run")

        self_samples = 0
        for (_filename, _lineno, name), info in collector.result.items():
            if name == target:
                self_samples += int(info.get("direct_calls", 0) or 0)

        if self_samples == 0:
            self_samples = sum(
                int(info.get("direct_calls", 0) or 0)
                for info in collector.result.values()
            )

        return (self_samples * interval_s) / n_calls


export_as_benchmark = [SampleTimeBenchmark]
