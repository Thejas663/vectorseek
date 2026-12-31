"""Test-only local HTTP client and owned process lifecycle."""

import os
import re
import select
import signal
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from threading import Event
from time import perf_counter

import httpx2

ROOT = Path(__file__).resolve().parents[2]
V1 = "/api/v1/"
FIRST = {"If-Match": '"1"'}


def elapsed(start):
    return (perf_counter() - start) * 1000


class API:
    def __init__(self, client, pid=None):
        self.client = client
        self.pid = pid

    def rss_mib(self):
        return int(subprocess.check_output(["ps", "-o", "rss=", "-p", str(self.pid)])) / 1024

    def call(self, method, path, expected=200, code=None, **kwargs):
        response = self.client.request(method, V1 + path, **kwargs)
        assert response.status_code == expected, (
            method,
            path,
            response.status_code,
            response.text[:240],
        )
        if not path.startswith(("ingestion/", "health")):
            assert response.headers["cache-control"] == "no-store"
        data = response.json()
        if code:
            assert data["code"] == code
        if expected == 503:
            assert response.headers["retry-after"] == "1"
        return data

    def status(self):
        return self.call("GET", "workspace/status")

    def search(self, query, **options):
        return self.call("POST", "search", json={"query": query, **options})

    def citation(self, hit):
        evidence = hit["evidence"]
        page = self.call(
            "GET",
            f"documents/{evidence['document_id']}/pages/"
            f"{evidence['page_number']}?version={evidence['version']}",
        )
        for field in ("document_id", "version", "file_revision", "page_id", "page_text_revision"):
            assert page[field] == evidence[field]
        assert page["number"] == evidence["page_number"]
        assert (
            page["text"][evidence["source_start"] : evidence["source_end"]] == evidence["excerpt"]
        )

    def runtime(self):
        status = self.status()
        runtime = status["runtime"]
        assert status["collection_revision"] == status["indexed_revision"]
        assert runtime["encoder_initializations"] == runtime["threads"] == 1
        if sys.platform == "darwin":
            assert runtime["openmp_runtimes"] == 1
        return runtime


@contextmanager
def connection(port, alive, pid=None):
    with httpx2.Client(base_url=f"http://127.0.0.1:{port}", timeout=90, trust_env=False) as client:
        deadline = perf_counter() + 20
        while alive() and perf_counter() < deadline:
            try:
                if client.get(V1 + "health", timeout=1).status_code == 200:
                    break
            except httpx2.TransportError:
                pass
            Event().wait(0.025)
        else:
            raise RuntimeError("Local API did not become healthy.")
        yield API(client, pid)


def _port(proc):
    """Read the actual kernel-assigned port from this child's Uvicorn startup log."""
    deadline = perf_counter() + 20
    data = b""
    while select.select([proc.stderr], [], [], max(0, deadline - perf_counter()))[0]:
        block = os.read(proc.stderr.fileno(), 4096)
        if not block or len(data) > 65536:
            break
        data += block
        if match := re.search(rb"Uvicorn running on http://127\.0\.0\.1:([0-9]+) ", data):
            return int(match[1])
    raise RuntimeError("Could not identify the owned server port. Check Uvicorn startup.")


@contextmanager
def server(path):
    env = dict(
        os.environ,
        VECTORSEEK_WORKSPACE_DB=str(path),
        VECTORSEEK_WORKSPACE_PORT="0",
        UVICORN_LOG_LEVEL="info",
        UVICORN_USE_COLORS="false",
        VECTORSEEK_CORS_ORIGINS='["http://127.0.0.1:3000","http://localhost:3000"]',
    )
    start = perf_counter()
    proc = subprocess.Popen([ROOT / "scripts/workspace.sh"], env=env, stderr=subprocess.PIPE)
    try:
        with connection(_port(proc), lambda: proc.poll() is None, proc.pid) as api:
            assert path.is_file() and proc.poll() is None
            yield api, elapsed(start)
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
        try:
            _, diagnostics = proc.communicate(timeout=20)
            if diagnostics:
                sys.stderr.buffer.write(diagnostics)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
        assert proc.returncode in (0, -signal.SIGINT, 130), proc.returncode
