"""Own one isolated Next production build and a matching local workspace API."""

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import httpx2
from dev import HOST, ROOT, available_port

from examples.search_corpus import EXAMPLES, NOTES

FRONT = ROOT / "frontend"
NEXT = ["node", "node_modules/next/dist/bin/next"]


def port(key, default):
    if not os.getenv(key):
        return available_port(default)
    value = int(os.environ[key])
    if not 1 <= value <= 65535:
        raise ValueError(f"Invalid {key}")
    with socket.socket() as probe:
        try:
            probe.bind((HOST, value))
        except OSError:
            raise RuntimeError(f"{key} is unavailable. Free that port or unset {key}.") from None
    return value


@contextmanager
def child(command, cwd, env, log):
    with log.open("wb") as output:
        proc = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            yield proc
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGINT)
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()


def wait_ready(proc, check, name):
    deadline = time.monotonic() + 45
    while proc.poll() is None and time.monotonic() < deadline:
        try:
            if check():
                return
        except httpx2.TransportError:
            pass
        time.sleep(0.1)
    raise RuntimeError(f"{name} did not start. Check ports, local dependencies and configuration.")


def seed(api):
    for name in NOTES:
        data = (EXAMPLES / "cricket" / name).read_bytes()
        reply = api.post("/api/v1/documents/file", files={"file": (name, data, "text/plain")})
        if reply.status_code != 201:
            hint = (
                "Check VECTORSEEK_FILE_LIMITS for restrictive file or extraction limits."
                if reply.status_code in (413, 422)
                else "Verify the search lock and run ./scripts/demo-search.sh --setup."
            )
            raise RuntimeError(f"Demo upload failed for {name} (HTTP {reply.status_code}). {hint}")
    status = api.get("/api/v1/workspace/status").json()
    if (
        status["documents"],
        status["occurrences"],
        status["history"],
        status["runtime"]["encoder_initializations"],
        status["indexed_revision"],
    ) != (12, 15, 0, 0, None):
        raise RuntimeError("Demo collection verification failed.")


class Site:
    def __init__(self, directory, demo, db=None):
        self.directory = directory
        self.demo = demo
        self.web_port = port("VECTORSEEK_WEB_PORT", 3010)
        self.api_port = port("VECTORSEEK_WORKSPACE_PORT", 8010)
        if self.web_port == self.api_port:
            raise ValueError("Use different web and API ports.")
        self.web = f"http://{HOST}:{self.web_port}"
        self.api = f"http://{HOST}:{self.api_port}"
        self.env = dict(
            os.environ,
            NEXT_TELEMETRY_DISABLED="1",
            NEXT_PUBLIC_API_URL=self.api,
            NEXT_PUBLIC_WORKSPACE="demo" if demo else "personal",
            VECTORSEEK_WORKSPACE_PORT=str(self.api_port),
            VECTORSEEK_CORS_ORIGINS=json.dumps([self.web, f"http://localhost:{self.web_port}"]),
            UVICORN_LOG_LEVEL="info",
            UVICORN_USE_COLORS="false",
        )
        if demo or db:
            self.env["VECTORSEEK_WORKSPACE_DB"] = str(directory / "demo.sqlite3" if demo else db)
        self.project = directory / "site"
        self.nonce = uuid4().hex

    def build(self):
        self.project.mkdir()
        for sub in ("src", "public"):
            shutil.copytree(FRONT / sub, self.project / sub)
        for name in (
            "package.json",
            "tsconfig.json",
            "next.config.ts",
            "postcss.config.mjs",
        ):
            shutil.copy2(FRONT / name, self.project / name)
        (self.project / "node_modules").symlink_to(FRONT / "node_modules", target_is_directory=True)
        (self.project / "public" / "instance.txt").write_text(self.nonce)
        # Webpack supports a symlink to the checkout's installed modules outside this scratch tree.
        log = self.directory / "build.log"
        with child([*NEXT, "build", "--webpack"], self.project, self.env, log) as build:
            if build.wait(timeout=240):
                print(log.read_text()[-3000:], file=sys.stderr)
                raise RuntimeError("Next production build failed.")

    @contextmanager
    def backend(self):
        log = self.directory / "api.log"
        with (
            child([ROOT / "scripts/workspace.sh"], ROOT, self.env, log) as proc,
            httpx2.Client(base_url=self.api, trust_env=False, timeout=15) as api,
        ):
            # Require successful binding by our child before contacting any listener.
            wait_ready(
                proc,
                lambda: (
                    f"Uvicorn running on {self.api} " in log.read_text()
                    and api.get("/api/v1/health").status_code == 200
                ),
                "Workspace API",
            )
            response = api.get("/api/v1/workspace/status")
            if response.status_code != 200 or response.json().get("enabled") is not True:
                raise RuntimeError("Workspace unavailable. Check SQLite and workspace settings.")
            if self.demo:
                if response.json()["collection_revision"] != 0:
                    raise RuntimeError("Refusing to seed a nonempty workspace.")
                seed(api)
            yield proc

    @contextmanager
    def frontend(self):
        command = [*NEXT, "start", "--hostname", HOST, "--port", str(self.web_port)]
        with (
            child(command, self.project, self.env, self.directory / "web.log") as proc,
            httpx2.Client(base_url=self.web, trust_env=False, timeout=5) as web,
        ):
            wait_ready(
                proc,
                lambda: (
                    web.get("/instance.txt").text == self.nonce
                    and web.get("/workspace").status_code == 200
                ),
                "Workspace website",
            )
            yield proc


def interrupt(*_):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--demo", action="store_true", help="Start a temporary coaching collection."
    )
    args = parser.parse_args()
    os.umask(0o077)
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, interrupt)
    try:
        with TemporaryDirectory(prefix="vectorseek-web-") as tmp:
            site = Site(Path(tmp), args.demo)
            print("Building the local workspace…", file=sys.stderr, flush=True)
            site.build()
            with site.backend() as api, site.frontend() as web:
                if api.poll() is not None:
                    raise RuntimeError("Workspace API stopped during startup.")
                print(f"{site.web}/workspace", flush=True)
                print(
                    "Temporary demo · Changes disappear on shutdown."
                    if args.demo
                    else "Personal collection · Changes persist in SQLite.",
                    flush=True,
                )
                print(f"API {site.api} · Ctrl-C stops both services.", flush=True)
                while api.poll() is None and web.poll() is None:
                    time.sleep(0.25)
                raise RuntimeError("A workspace child exited. Both services have been stopped.")
    except KeyboardInterrupt:
        return 0
    except (
        OSError,
        RuntimeError,
        ValueError,
        httpx2.HTTPError,
        subprocess.TimeoutExpired,
    ) as exc:
        print(f"Workspace startup or runtime error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
