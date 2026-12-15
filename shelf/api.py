"""Local HTTP API and static UI for Project Shelf."""

from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import system
from .core import Project, build_project, discover, find_env_example, payload, set_override
from .runner import Runner

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
APP_DIR = Path(__file__).resolve().parent.parent

app = FastAPI(title="Project Shelf", version="0.2.0")
runner = Runner()
state: dict[str, Path] = {"root": Path(os.environ.get("SHELF_ROOT", "~/projects")).expanduser()}
cache: dict[str, Project] = {}
scan_cache: dict = {"root": None, "at": 0.0, "projects": []}
SCAN_TTL = 5.0


class CleanRequest(BaseModel):
    items: list[str]


class GroupRequest(BaseModel):
    name: str


class AutostartRequest(BaseModel):
    enabled: bool


def _project(project_id: str) -> Project:
    project = cache.get(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="project not found — rescan first")
    return project


@app.on_event("startup")
def _restore_sessions() -> None:
    try:
        runner.restore([str(state["root"])])
    except Exception:
        pass


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/projects")
def list_projects(root: str | None = None) -> dict:
    if root:
        state["root"] = Path(root).expanduser()
    root_path = state["root"]
    if not root_path.exists():
        raise HTTPException(status_code=400, detail=f"folder not found: {root_path}")

    if scan_cache["root"] == str(root_path) and time.time() - scan_cache["at"] < SCAN_TTL:
        projects = scan_cache["projects"]
    else:
        projects = discover(root_path)
        scan_cache.update({"root": str(root_path), "at": time.time(), "projects": projects})

    cache.clear()
    cache.update({project.id: project for project in projects})

    items = []
    for project in projects:
        data = payload(project)
        session = runner.get(project.id)
        job = runner.job(project.id)
        running = bool(session and session.alive)
        data["running"] = running
        data["fixing"] = bool(job and job.alive)
        data["url"] = session.url if session else None
        data["exit_code"] = session.exit_code if session else None
        if running:
            data["checks"]["status"] = "running"
        items.append(data)

    return {"root": str(root_path), "projects": items}


@app.post("/api/projects/{project_id}/run")
def run_project(project_id: str) -> dict:
    session, error = runner.start(_project(project_id))
    if error:
        raise HTTPException(status_code=400, detail=error)
    return {"ok": True, "pid": session.proc.pid if session and session.proc else None}


@app.post("/api/projects/{project_id}/stop")
def stop_project(project_id: str) -> dict:
    _project(project_id)
    runner.stop(project_id)
    return {"ok": True}


@app.post("/api/projects/{project_id}/fix")
def fix_project(project_id: str) -> dict:
    project = _project(project_id)
    steps: list[dict] = []
    path = Path(project.path)

    example = find_env_example(path)
    if example is not None and not (path / ".env").exists():
        try:
            shutil.copyfile(example, path / ".env")
            steps.append({"step": "env", "ok": True, "detail": "created .env from example"})
        except OSError as exc:
            steps.append({"step": "env", "ok": False, "detail": str(exc)})

    session = runner.get(project.id)
    if project.port and system.port_owner(project.port) and not (session and session.alive):
        owner = system.port_owner(project.port) or {}
        if project.stack == "node":
            steps.append(
                {
                    "step": "port",
                    "ok": False,
                    "detail": f"port {project.port} held by {owner.get('process') or 'another process'} — kill it in Ports",
                }
            )
        else:
            new_port = system.free_port(project.port + 1)
            set_override(project.path, new_port)
            scan_cache["at"] = 0.0
            project = build_project(path) or project
            cache[project.id] = project
            steps.append({"step": "port", "ok": True, "detail": f"moved to {new_port}"})

    if project.install_cmds:
        job, error = runner.fix(project)
        if error:
            steps.append({"step": "deps", "ok": False, "detail": error})
        else:
            steps.append({"step": "deps", "ok": True, "detail": "installing dependencies"})

    if not steps:
        steps.append({"step": "none", "ok": True, "detail": "nothing to fix"})
    return {"steps": steps, "project": payload(project)}


@app.get("/api/projects/{project_id}/logs")
def project_logs(project_id: str) -> dict:
    session = runner.get(project_id)
    job = runner.job(project_id)
    if job is not None and (job.alive or not (session and session.alive)):
        with job.lock:
            lines = list(job.lines)
        return {
            "running": job.alive,
            "lines": lines,
            "url": None,
            "exit_code": job.exit_code,
            "cmd": "fix",
            "kind": "fix",
        }
    if session is None:
        return {"running": False, "lines": [], "url": None, "exit_code": None, "kind": None}
    with session.lock:
        lines = list(session.lines)
    return {
        "running": session.alive,
        "lines": lines,
        "url": session.url,
        "exit_code": session.exit_code,
        "cmd": " ".join(session.cmd),
        "kind": "run",
    }


@app.get("/api/projects/{project_id}/disk")
def project_disk(project_id: str) -> dict:
    return system.disk_report(_project(project_id).path)


@app.post("/api/projects/{project_id}/clean")
def project_clean(project_id: str, body: CleanRequest) -> dict:
    project = _project(project_id)
    session = runner.get(project.id)
    if session and session.alive:
        raise HTTPException(status_code=400, detail="stop the project before cleaning")
    return system.clean_dirs(project.path, body.items)


@app.get("/api/system")
def system_info() -> dict:
    status = system.autostart_status()
    return {
        "node": system.node_version(),
        "python": f"{sys.version_info.major}.{sys.version_info.minor}",
        "ports": len(system.list_ports()),
        "wsl": system.wsl_distros(),
        "autostart": bool(status.get("enabled")),
        "version": app.version,
    }


@app.get("/api/activity")
def activity() -> dict:
    return {"events": list(runner.events)[-50:][::-1]}


@app.get("/api/ports")
def ports() -> dict:
    rows = system.list_ports()
    owners = {project.port: project for project in cache.values() if project.port}
    for row in rows:
        project = owners.get(row["port"])
        own = row.get("pid") == os.getpid()
        row["own"] = own
        row["project"] = project.name if project else ("shelf" if own else None)
    return {"ports": rows}


@app.post("/api/ports/{port}/kill")
def kill_port(port: int) -> dict:
    owner = system.port_owner(port)
    if not owner or not owner.get("pid"):
        raise HTTPException(status_code=404, detail="no process on that port")
    if owner["pid"] == os.getpid():
        raise HTTPException(status_code=400, detail="refusing to kill the shelf server")
    ok = system.kill_pid(owner["pid"])
    return {"ok": ok}


@app.get("/api/groups")
def groups() -> dict:
    projects = list(cache.values())
    if not projects:
        projects = discover(state["root"])
    names = {project.id: project.name for project in projects}
    result = system.build_groups(projects)
    for group in result:
        group["names"] = [names[project_id] for project_id in group["projects"]]
    return {"groups": result}


@app.post("/api/groups/start")
def group_start(body: GroupRequest) -> dict:
    projects = list(cache.values())
    for group in system.build_groups(projects):
        if group["name"] == body.name:
            ordered = [cache[project_id] for project_id in group["projects"] if project_id in cache]
            runner.start_group(ordered)
            return {"ok": True, "started": len(ordered)}
    raise HTTPException(status_code=404, detail="group not found")


@app.post("/api/groups/stop")
def group_stop(body: GroupRequest) -> dict:
    projects = list(cache.values())
    for group in system.build_groups(projects):
        if group["name"] == body.name:
            ordered = [cache[project_id] for project_id in group["projects"] if project_id in cache]
            runner.stop_group(ordered)
            return {"ok": True, "stopped": len(ordered)}
    raise HTTPException(status_code=404, detail="group not found")


@app.get("/api/wsl")
def wsl() -> dict:
    distros = system.wsl_distros()
    return {
        "available": bool(distros),
        "distros": [
            {"name": name, "root": f"\\\\wsl.localhost\\{name}\\home"}
            for name in distros
        ],
    }


@app.get("/api/autostart")
def autostart_get() -> dict:
    return system.autostart_status()


@app.post("/api/autostart")
def autostart_set(body: AutostartRequest) -> dict:
    return system.set_autostart(body.enabled, str(APP_DIR), sys.executable)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "root": str(state["root"]), "version": "0.2.0"}


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
