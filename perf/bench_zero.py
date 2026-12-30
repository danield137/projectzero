from __future__ import annotations

import logging
import random

import numpy as np
import pyperf
from zero import create_app

SEEDS = 5
TICKS = 100


def run_simulation() -> None:
    """Run the default world once per seed.

    Any change in behaviour sends a seed down another random path. Over 300 ticks, that alone makes a run
    about 15% faster or slower. Over five runs of 100 ticks, it stays near 1%.
    """
    logging.getLogger("zero").setLevel(logging.CRITICAL)
    for seed in range(SEEDS):
        random.seed(seed)
        np.random.seed(seed)
        app = create_app()
        app.setup()
        for _ in range(TICKS):
            app.step()


def main() -> None:
    runner = pyperf.Runner()
    runner.bench_func("simulation", run_simulation)


if __name__ == "__main__":
    main()
