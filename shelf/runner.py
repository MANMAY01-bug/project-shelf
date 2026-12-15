"""Run dev servers, fix jobs and persisted sessions."""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

from .core import Project, build_project, port_in_use

URL_RE = re.compile(r"https?://(?:localhost|127\.0\.0\.1)(?::\d+)?[^\s'\"<>]*")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

STATE_PATH = Path.home() / ".shelf" / "state.json"


def _creationflags() -> int:
    return subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0


class Session:
    def __init__(self, project: Project) -> None:
        self.project_id = project.id
        self.name = project.name
        self.path = project.path
        self.cmd = list(project.run_cmd or [])
        self.lines: deque[str] = deque(maxlen=500)
        self.url: str | None = None
        self.started_at = time.time()
        self.exit_code: int | None = None
        self.proc: subprocess.Popen | None = None
        self.lock = threading.Lock()

    @property
    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def pump(self) -> None:
        assert self.proc is not None and self.proc.stdout is not None
        for raw in self.proc.stdout:
            line = ANSI_RE.sub("", raw.replace("\r", "")).rstrip("\n")
            with self.lock:
                self.lines.append(line)
                if not self.url:
                    match = URL_RE.search(line)
                    if match:
                        self.url = match.group(0)
        self.exit_code = self.proc.poll()


class Job:
    """A one-shot sequence of commands (install, fix)."""

    def __init__(self, project_id: str, name: str, commands: list[list[str]], cwd: str, on_done=None) -> None:
        self.project_id = project_id
        self.name = name
        self.commands = commands
        self.cwd = cwd
        self.on_done = on_done
        self.lines: deque[str] = deque(maxlen=500)
        self.started_at = time.time()
        self.exit_code: int | None = None
        self.lock = threading.Lock()
        self._alive = True

    @property
    def alive(self) -> bool:
        return self._alive

    def append(self, line: str) -> None:
        with self.lock:
            self.lines.append(line)

    def run(self) -> None:
        try:
            self._run()
        finally:
            if self.on_done:
                try:
                    self.on_done(self.exit_code)
                except Exception:
                    pass

    def _run(self) -> None:
        for command in self.commands:
            self.append("$ " + " ".join(command))
            try:
                proc = subprocess.Popen(
                    command,
                    cwd=self.cwd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    start_new_session=(os.name != "nt"),
                    creationflags=_creationflags(),
                )
            except (OSError, ValueError) as exc:
                self.append(f"error: {exc}")
                self.exit_code = 127
                self._alive = False
                return
            assert proc.stdout is not None
            for raw in proc.stdout:
                self.append(ANSI_RE.sub("", raw.replace("\r", "")).rstrip("\n"))
            code = proc.wait()
            self.exit_code = code
            if code != 0:
                self.append(f"exit {code}")
                self._alive = False
                return
        self.exit_code = 0
        self.append("done")
        self._alive = False


class Runner:
    def __init__(self) -> None:
        self.sessions: dict[str, Session] = {}
        self.jobs: dict[str, Job] = {}
        self.events: deque[dict] = deque(maxlen=200)
        self.lock = threading.Lock()

    def record(self, project: str, path: str, action: str, detail: str = "") -> None:
        self.events.append(
            {
                "ts": time.time(),
                "project": project,
                "path": path,
                "action": action,
                "detail": detail,
            }
        )

    # ------------------------------------------------------------ sessions

    def get(self, project_id: str) -> Session | None:
        return self.sessions.get(project_id)

    def job(self, project_id: str) -> Job | None:
        return self.jobs.get(project_id)

    def busy(self, project_id: str) -> bool:
        session = self.sessions.get(project_id)
        job = self.jobs.get(project_id)
        return bool((session and session.alive) or (job and job.alive))

    def start(self, project: Project) -> tuple[Session | None, str | None]:
        existing = self.sessions.get(project.id)
        if existing and existing.alive:
            return existing, None
        if self.busy(project.id):
            return None, "a fix job is already running for this project"
        if not project.run_cmd:
            return None, "no run command detected for this stack"

        env = dict(os.environ)
        if project.stack == "node" and project.port:
            env["PORT"] = str(project.port)
        try:
            proc = subprocess.Popen(
                project.run_cmd,
                cwd=project.path,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                start_new_session=(os.name != "nt"),
                creationflags=_creationflags(),
            )
        except (OSError, ValueError) as exc:
            self.record(project.name, project.path, "start failed", str(exc))
            return None, str(exc)

        session = Session(project)
        session.proc = proc
        self.sessions[project.id] = session
        threading.Thread(target=session.pump, daemon=True).start()
        self.persist()
        self.record(project.name, project.path, "started")
        return session, None

    def stop(self, project_id: str) -> bool:
        session = self.sessions.get(project_id)
        if not session or not session.proc:
            return False
        if session.proc.poll() is not None:
            self.persist()
            return True
        try:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(session.proc.pid), "/T", "/F"],
                    capture_output=True,
                )
            else:
                os.killpg(os.getpgid(session.proc.pid), signal.SIGTERM)
        except (OSError, ProcessLookupError):
            try:
                session.proc.terminate()
            except OSError:
                pass
        self.persist()
        self.record(session.name, session.path, "stopped")
        return True

    # ------------------------------------------------------------ jobs

    def fix(self, project: Project) -> tuple[Job | None, str | None]:
        if self.busy(project.id):
            return None, "project is already running"
        if not project.install_cmds:
            return None, "nothing to install for this stack"
        job = Job(
            project.id,
            project.name,
            project.install_cmds,
            project.path,
            on_done=lambda code: self.record(
                project.name,
                project.path,
                "fix done" if code == 0 else "fix failed",
                f"exit {code}",
            ),
        )
        self.jobs[project.id] = job
        threading.Thread(target=job.run, daemon=True).start()
        self.record(project.name, project.path, "fix started")
        return job, None

    # ------------------------------------------------------------ groups

    def start_group(self, projects: list[Project]) -> None:
        def work() -> None:
            for project in projects:
                self.start(project)
                deadline = time.time() + 15
                while time.time() < deadline:
                    session = self.sessions.get(project.id)
                    if session and not session.alive:
                        break
                    if session and session.url:
                        break
                    if project.port:
                        from .core import port_in_use

                        if port_in_use(project.port):
                            break
                    time.sleep(0.3)
                time.sleep(0.4)

        threading.Thread(target=work, daemon=True).start()

    def stop_group(self, projects: list[Project]) -> None:
        for project in projects:
            self.stop(project.id)

    # ------------------------------------------------------------ state

    def persist(self) -> None:
        paths = [session.path for session in self.sessions.values() if session.alive]
        try:
            STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
            STATE_PATH.write_text(json.dumps({"running": paths}, indent=2), encoding="utf-8")
        except OSError:
            pass

    def restore(self, roots: list[str]) -> list[str]:
        try:
            data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        started = []
        for path in data.get("running", []):
            if not any(path.startswith(root) for root in roots):
                continue
            project = build_project(Path(path))
            if not project or not project.run_cmd:
                continue
            if project.port:
                from .core import port_in_use

                if port_in_use(project.port):
                    continue
            session, error = self.start(project)
            if session and not error:
                started.append(path)
        return started
