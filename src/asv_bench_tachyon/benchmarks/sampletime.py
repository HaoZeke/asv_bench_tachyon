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
    sample_hot_path.sample_save_profile = True  # write flamegraph HTML

Profile HTML lands under ``.asv/profiles/tachyon/`` (override with
``ASV_BENCH_TACHYON_PROFILE_DIR``). Publish into asv-tachyon with::

    python -m asv_bench_tachyon profiles publish --html-dir .asv/html
"""

from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path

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
    from profiling.sampling.stack_collector import FlamegraphCollector
except ImportError as exc:  # pragma: no cover
    raise NotRequired(
        "SampleTimeBenchmark requires Python 3.15+ with profiling.sampling"
    ) from exc


_MODE = {
    "wall": PROFILING_MODE_WALL,
    "cpu": PROFILING_MODE_CPU,
    "gil": PROFILING_MODE_GIL,
}


class _FanOutCollector:
    """Forward stack samples to multiple Tachyon collectors.

    ``profiling.sampling.sample`` reads ``sample_interval_usec`` and may call
    ``set_stats`` on the collector object it is given.
    """

    def __init__(self, *collectors):
        if not collectors:
            raise ValueError("need at least one collector")
        self.collectors = collectors
        self.sample_interval_usec = collectors[0].sample_interval_usec

    def collect(self, stack_frames, timestamps_us=None):
        for c in self.collectors:
            c.collect(stack_frames, timestamps_us=timestamps_us)

    def collect_failed_sample(self):
        for c in self.collectors:
            if hasattr(c, "collect_failed_sample"):
                c.collect_failed_sample()

    def set_stats(self, *args, **kwargs):
        for c in self.collectors:
            if hasattr(c, "set_stats"):
                c.set_stats(*args, **kwargs)

    def export(self, filename):  # pragma: no cover - unused by sampler
        raise NotImplementedError("export each collector separately")


def _truthy(val) -> bool:
    if isinstance(val, bool):
        return val
    if val is None:
        return False
    return str(val).strip().lower() in {"1", "true", "yes", "on"}


def _want_profile(attr_sources) -> bool:
    if _truthy(os.environ.get("ASV_BENCH_TACHYON_PROFILE")):
        return True
    if os.environ.get("ASV_BENCH_TACHYON_PROFILE_DIR"):
        return True
    return _truthy(_get_first_attr(attr_sources, "sample_save_profile", False))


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
        self.sample_save_profile = _want_profile(attr_sources)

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

        pstats = PstatsCollector(sample_interval_usec=interval_usec)
        flame: FlamegraphCollector | None = None
        if self.sample_save_profile:
            flame = FlamegraphCollector(sample_interval_usec=interval_usec)
            collector = _FanOutCollector(pstats, flame)
        else:
            collector = pstats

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

        thread = threading.Thread(target=_sampler, name="asv-bench-tachyon-sample")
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
        for (_filename, _lineno, name), info in pstats.result.items():
            if name == target:
                self_samples += int(info.get("direct_calls", 0) or 0)

        if self_samples == 0:
            self_samples = sum(
                int(info.get("direct_calls", 0) or 0)
                for info in pstats.result.values()
            )

        if flame is not None:
            self._save_flamegraph(flame)

        return (self_samples * interval_s) / n_calls

    def _save_flamegraph(self, flame: FlamegraphCollector) -> None:
        from asv_bench_tachyon.profiles import (
            default_profile_dir,
            profile_path_for,
            register_profile,
        )

        profile_dir = default_profile_dir()
        out = profile_path_for(self.name, profile_dir)
        out.parent.mkdir(parents=True, exist_ok=True)
        # FlamegraphCollector.export prints and writes HTML
        flame.export(str(out))
        if out.is_file():
            register_profile(self.name, out, profile_dir=profile_dir)


export_as_benchmark = [SampleTimeBenchmark]
