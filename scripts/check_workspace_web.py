"""Production UI verification with disposable demo and persistent rehearsal databases."""

import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from workspace_web import FRONT, ROOT, Site

from examples.file_samples import coaching_pdf


def interrupted_search(site, directory, command):
    """Keep the test-only constructor patch inside this isolated process."""
    from app.retrieval import index
    from examples.workspace_faults import controlled

    build = index.ExactIndex
    attempts = 0

    def fail_once(records, rows):
        nonlocal attempts
        attempts += 1
        index.validate(rows, 1)
        if attempts == 1:
            raise RuntimeError("Test-only publication failure")
        return build(records, rows)

    with (
        controlled(directory / "failed-build.db", port=site.api_port, origin=site.web) as (api, _),
        patch.object(index, "ExactIndex", side_effect=fail_once),
    ):
        subprocess.run(command("publication"), cwd=ROOT, check=True, timeout=120)
        status = api.status()
        assert attempts == 2 and status["collection_revision"] == 1 and status["history"] == 0
        assert status["runtime"]["vector_builds"] == 2 and status["runtime"]["exact_builds"] == 1


def exercise(demo):
    with TemporaryDirectory(prefix="vectorseek-browser-") as scratch:
        directory = Path(scratch)
        site = Site(directory, demo, directory / "rehearsal.sqlite3")
        pdf = directory / "running.pdf"
        pdf.write_bytes(coaching_pdf())
        captures = ROOT / "tmp" / "phase08" / "regression"

        def command(scenario):
            return [
                "node",
                FRONT / "live" / "workspace.mjs",
                site.web,
                site.api,
                scenario,
                captures,
                pdf,
            ]

        site.build()
        with site.frontend():
            for scenario in ["demo"] if demo else ["import", "edit", "recover"]:
                with site.backend():
                    subprocess.run(
                        command(scenario),
                        cwd=ROOT,
                        check=True,
                        timeout=180,
                    )
            if not demo:
                interrupted_search(site, directory, command)


if __name__ == "__main__":
    os.umask(0o077)
    exercise(True)
    exercise(False)
