from __future__ import annotations

import argparse
import statistics
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROUNDS = 15
LIMIT_PERCENT = 10  # on GitHub's machines, identical code came out up to 2.6% apart

TIMED = "import time; {setup}; start = time.process_time(); {run}; print(time.process_time() - start)"
BENCHMARKS = {
    "engine": TIMED.format(
        setup="from perf.bench_ecs import BenchConfig, run_benchmark",
        run="run_benchmark(BenchConfig(ticks=30))",
    ),
    "simulation": TIMED.format(
        setup="from perf.bench_zero import run_simulation",
        run="run_simulation()",
    ),
}


def cpu_seconds(checkout: Path, benchmark: str) -> float:
    """Time one of this checkout's benchmarks against the packages installed in `checkout`."""
    command = [checkout / ".venv/bin/python", "-c", BENCHMARKS[benchmark]]
    return float(subprocess.run(command, cwd=REPO, stdout=subprocess.PIPE, text=True, check=True).stdout)


def percent_slower(base: Path, benchmark: str) -> float:
    """How much more CPU time a benchmark takes with this checkout than with the base.

    GitHub's machines change speed all the time, so each run is only compared with the one next to it.
    The median then drops the odd lucky run, which is up to 25% faster and would decide a best-of-N.
    """
    ratios = []
    for i in range(ROUNDS):
        order = (base, REPO) if i % 2 else (REPO, base)
        seconds = {checkout: cpu_seconds(checkout, benchmark) for checkout in order}
        ratios.append(seconds[REPO] / seconds[base])
    return 100 * (statistics.median(ratios) - 1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fail if the benchmarks run slower here than in another checkout")
    parser.add_argument("base", type=Path, help="checkout to compare with; run `uv sync --all-groups` in it first")
    base = parser.parse_args().base.resolve()

    too_slow = []
    for benchmark in BENCHMARKS:
        cpu_seconds(REPO, benchmark)  # a benchmark that is broken here must fail, not get skipped
        try:
            cpu_seconds(base, benchmark)
        except subprocess.CalledProcessError:
            print(f"{benchmark}: skipped, because {base.name} can't run this version of it (error above)", flush=True)
            continue
        change = percent_slower(base, benchmark)
        print(f"{benchmark}: {change:+.1f}% CPU time compared with {base.name}", flush=True)
        if change > LIMIT_PERCENT:
            too_slow.append(benchmark)
    if too_slow:
        sys.exit(f"More than {LIMIT_PERCENT}% slower than {base.name}: {', '.join(too_slow)}")


if __name__ == "__main__":
    main()
