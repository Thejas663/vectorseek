"""Production UI verification with disposable demo and persistent rehearsal databases."""

import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from workspace_web import FRONT, ROOT, Site

from examples.file_samples import coaching_pdf


def exercise(demo):
    with TemporaryDirectory(prefix="vectorseek-browser-") as scratch:
        directory = Path(scratch)
        site = Site(directory, demo, directory / "rehearsal.sqlite3")
        pdf = directory / "running.pdf"
        pdf.write_bytes(coaching_pdf())
        captures = ROOT / "tmp" / "phase08" / "regression"
        site.build()
        with site.frontend():
            for scenario in ["demo"] if demo else ["import", "edit", "recover"]:
                with site.backend():
                    subprocess.run(
                        [
                            "node",
                            FRONT / "live" / "workspace.mjs",
                            site.web,
                            site.api,
                            scenario,
                            captures,
                            pdf,
                        ],
                        cwd=ROOT,
                        check=True,
                        timeout=180,
                    )


if __name__ == "__main__":
    os.umask(0o077)
    exercise(True)
    exercise(False)
