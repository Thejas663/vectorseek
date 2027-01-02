"""Reproducible entry points. Keep each heavy stage in its own process."""

import argparse
import os
from pathlib import Path
from tempfile import mkdtemp

from .fixture import ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["quality", "latency", "recovery"])
    stage = parser.parse_args().stage
    os.umask(0o077)
    base = ROOT / "tmp" / "phase09"
    base.mkdir(parents=True, exist_ok=True)
    output = Path(mkdtemp(prefix=stage + "-", dir=base))
    print("Local output", output.relative_to(ROOT), flush=True)
    if stage == "quality":
        from .quality import run
    elif stage == "latency":
        from .latency import run
    else:
        from .recovery import run
    run(output)


if __name__ == "__main__":
    main()
