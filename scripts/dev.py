"""Run just this checkout's two development servers on available loopback ports."""

import errno
import json
import os
import signal
import socket
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"


def available_port(preferred: int) -> int:
    for port in range(preferred, preferred + 100):
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((HOST, port))
                probe.listen()
            except OSError as error:
                if error.errno != errno.EADDRINUSE:
                    raise
                continue
            if port != preferred:
                print(f"Port {preferred} is busy. Using {port}.", flush=True)
            return port
    raise SystemExit(f"No free port in {preferred}-{preferred + 99}.")


def stop(children: list[subprocess.Popen]) -> None:
    # Each server owns a new process group, including its reload workers.
    for process in children:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGTERM)
    for process in children:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()


def main() -> int:
    frontend_port = available_port(3000)
    backend_port = available_port(8000)
    web = f"http://{HOST}:{frontend_port}"
    api = f"http://{HOST}:{backend_port}"
    print(f"Frontend {web}\nAPI {api}\nDocs {api}/docs\nStop both with Ctrl-C.", flush=True)
    origins = json.dumps([web, f"http://localhost:{frontend_port}"])
    children: list[subprocess.Popen] = []
    interrupted = 0

    def request_stop(signum: int, _frame: object) -> None:
        nonlocal interrupted
        interrupted = signum

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGHUP, request_stop)
    try:
        children.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--reload",
                    "--reload-dir",
                    "app",
                    "--host",
                    HOST,
                    "--port",
                    str(backend_port),
                ],
                cwd=ROOT / "backend",
                env={
                    **os.environ,
                    "VECTORSEEK_CORS_ORIGINS": origins,
                    "VECTORSEEK_WORKSPACE_ENABLED": "false",
                },
                start_new_session=True,
            )
        )
        children.append(
            subprocess.Popen(
                [
                    "node",
                    "node_modules/next/dist/bin/next",
                    "dev",
                    "--hostname",
                    HOST,
                    "--port",
                    str(frontend_port),
                ],
                cwd=ROOT / "frontend",
                env={**os.environ, "NEXT_PUBLIC_API_URL": api, "NEXT_PUBLIC_WORKSPACE": ""},
                start_new_session=True,
            )
        )
        while not interrupted:
            for process in children:
                code = process.poll()
                if code is not None:
                    print(f"Server exited ({code}). Stopping both services.", file=sys.stderr)
                    return code if code > 0 else 1
            time.sleep(0.25)
        return 128 + interrupted
    finally:
        stop(children)


if __name__ == "__main__":
    sys.exit(main())
