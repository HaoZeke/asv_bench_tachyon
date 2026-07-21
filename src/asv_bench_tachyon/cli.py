"""Optional diagnostic CLI. The ASV *metric* plugin is SampleTimeBenchmark."""

from __future__ import annotations

import sys

import click

from asv_bench_tachyon import __version__


@click.group()
@click.version_option(__version__, prog_name="asv-tachyon")
def cli() -> None:
    """Tachyon helpers. Metric benchmarks use def sample_*(...): under asv run."""


@cli.command("doctor")
def doctor() -> None:
    """Check that profiling.sampling is importable (Python 3.15+)."""
    try:
        import profiling.sampling  # noqa: F401
        from profiling.sampling.sample import sample  # noqa: F401
    except ImportError as exc:
        click.echo(f"FAIL: {exc}", err=True)
        raise SystemExit(1)
    click.echo(f"ok: Python {sys.version.split()[0]} has profiling.sampling")
    click.echo("metric: define def sample_foo(): ... and pip install asv_bench_tachyon")
    click.echo("        then asv run --bench sample_foo")


if __name__ == "__main__":
    cli()
