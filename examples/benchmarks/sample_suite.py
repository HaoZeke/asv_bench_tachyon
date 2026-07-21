"""Sample suite: Tachyon sampling metrics via asv_bench_tachyon.

Requires asv_bench_tachyon on the ASV matrix (see ../asv.conf.json).
Functions named sample_* are picked up as SampleTimeBenchmark.
"""


class SampleSuite:
    """Two sample_* methods with different sample_mode settings."""

    def sample_hot_loop(self):
        """Pure-Python work; prefer cpu mode to ignore idle wait."""
        s = 0
        for i in range(200_000):
            s += i * i
        return s

    sample_hot_loop.sample_mode = "cpu"
    sample_hot_loop.sample_duration = 0.25
    sample_hot_loop.sample_interval_usec = 1000

    def sample_wall_sleep(self):
        """Includes a short sleep; wall mode counts elapsed time samples."""
        import time

        s = 0
        for i in range(50_000):
            s += i
        time.sleep(0.01)
        return s

    sample_wall_sleep.sample_mode = "wall"
    sample_wall_sleep.sample_duration = 0.2
