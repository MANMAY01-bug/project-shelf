"""Discovery, stack detection and health checks for local projects."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import system

IGNORED_DIRS = {
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "env", ".env",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist",
    "build", "target", ".next", ".nuxt", ".output", ".turbo", ".cache",
    "vendor", "bin", "obj", "coverage", ".idea", ".vscode", ".DS_Store",
}

ENV_EXAMPLES = (".env.example", ".env.sample", ".env.template", ".env.dist")

DEFAULT_PORTS = {
    "next": 3000, "nuxt": 3000, "vite": 5173, "astro": 4321, "remix": 3000,
    "svelte": 5173, "node": 3000, "django": 8000, "fastapi": 8000,
    "flask": 5000, "streamlit": 8501, "python": 8000, "static": 8000,
    "laravel": 8000, "php": 8000,
}

OVERRIDES_PATH = Path.home() / ".shelf" / "overrides.json"
_OVERRIDES_CACHE: dict = {"mtime": None, "data": {}}


@dataclass
class Project:
    id: str
    name: str
    path: str
    stack: str
    framework: str
    markers: list[str] = field(default_factory=list)
    scripts: dict[str, str] = field(default_factory=dict)
    run_cmd: list[str] | None = None
    install_cmds: list[list[str]] = field(default_factory=list)
    port: int | None = None
    pm: str | None = None
    wsl: str | None = None
    group: str | None = None
    mtime: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


def project_id(path: str | Path) -> str:
    return hashlib.sha1(str(path).encode("utf-8")).hexdigest()[:12]


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError):
        return {}


def read_toml(path: Path) -> dict:
    try:
        with path.open("rb") as fh:
            return tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def parse_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return values
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def find_env_example(path: Path) -> Path | None:
    for name in ENV_EXAMPLES:
        candidate = path / name
        if candidate.exists():
            return candidate
    return None


def venv_python(path: Path) -> str | None:
    candidates = [
        path / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"),
        path / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"),
        path / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


def python_bin(path: Path, wsl: bool = False) -> str:
    if wsl:
        if (path / ".venv" / "bin" / "python").exists():
            return ".venv/bin/python"
        return "python3"
    return venv_python(path) or ("python" if os.name == "nt" else "python3")


def _tool(name: str, wsl: bool) -> str:
    if wsl:
        return name
    return shutil.which(name) or name


def load_overrides() -> dict[str, int]:
    try:
        mtime = OVERRIDES_PATH.stat().st_mtime
    except OSError:
        return {}
    if _OVERRIDES_CACHE["mtime"] == mtime:
        return _OVERRIDES_CACHE["data"]
    try:
        raw = json.loads(OVERRIDES_PATH.read_text(encoding="utf-8"))
        data = {str(key): int(value) for key, value in raw.items()}
    except (OSError, ValueError, TypeError):
        data = {}
    _OVERRIDES_CACHE.update({"mtime": mtime, "data": data})
    return data


def set_override(path: str, port: int) -> None:
    data = load_overrides()
    data[str(path)] = port
    OVERRIDES_PATH.parent.mkdir(parents=True, exist_ok=True)
    OVERRIDES_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
    _OVERRIDES_CACHE["mtime"] = None


def detect_pm(path: Path) -> str:
    if (path / "pnpm-lock.yaml").exists():
        return "pnpm"
    if (path / "yarn.lock").exists():
        return "yarn"
    if (path / "bun.lockb").exists() or (path / "bun.lock").exists():
        return "bun"
    return "npm"


def detect_framework(stack: str, path: Path, deps: dict[str, str]) -> str:
    if stack == "node":
        for key in ("next", "nuxt", "@remix-run/react", "astro", "svelte", "@sveltejs/kit", "vite", "vue"):
            if key in deps:
                return {"@remix-run/react": "remix", "@sveltejs/kit": "svelte"}.get(key, key)
        if "express" in deps:
            return "express"
        if "react" in deps:
            return "react"
        return "node"
    if stack == "python":
        requirements = ""
        for name in ("requirements.txt", "pyproject.toml"):
            file = path / name
            if file.exists():
                try:
                    requirements += file.read_text(encoding="utf-8", errors="replace").lower()
                except OSError:
                    pass
        if (path / "manage.py").exists() or "django" in requirements:
            return "django"
        if "fastapi" in requirements or "uvicorn" in requirements:
            return "fastapi"
        if "flask" in requirements:
            return "flask"
        if "streamlit" in requirements:
            return "streamlit"
        return "python"
    if stack == "php":
        if (path / "artisan").exists():
            return "laravel"
        if (path / "bin" / "console").exists():
            return "symfony"
        return "php"
    return stack


def script_port(scripts: dict[str, str]) -> int | None:
    for value in scripts.values():
        match = re.search(r"(?:--port[= ]|-p\s+)(\d{2,5})", value)
        if match:
            return int(match.group(1))
    return None


def build_project(path: Path) -> Project | None:
    stack = None
    markers: list[str] = []
    if (path / "package.json").exists():
        stack = "node"
        markers.append("package.json")
    elif any((path / name).exists() for name in ("pyproject.toml", "requirements.txt", "setup.py", "manage.py")):
        stack = "python"
        markers += [name for name in ("pyproject.toml", "requirements.txt", "setup.py", "manage.py") if (path / name).exists()]
    elif (path / "go.mod").exists():
        stack = "go"
        markers.append("go.mod")
    elif (path / "Cargo.toml").exists():
        stack = "rust"
        markers.append("Cargo.toml")
    elif (path / "composer.json").exists():
        stack = "php"
        markers.append("composer.json")
    elif any(path.glob("*.csproj")) or any(path.glob("*.sln")):
        stack = "dotnet"
        markers.append("*.csproj")
    elif (path / "index.html").exists():
        stack = "static"
        markers.append("index.html")
    else:
        return None

    wsl_parts = system.wsl_parts(str(path))
    wsl = wsl_parts[0] if wsl_parts else None

    name = path.name
    scripts: dict[str, str] = {}
    deps: dict[str, str] = {}
    run_cmd: list[str] | None = None
    install_cmds: list[list[str]] = []
    env = parse_env(path / ".env")
    pm = detect_pm(path) if stack == "node" else None

    if stack == "node":
        package = read_json(path / "package.json")
        name = package.get("name") or name
        scripts = {k: str(v) for k, v in (package.get("scripts") or {}).items()}
        deps = {**(package.get("dependencies") or {}), **(package.get("devDependencies") or {})}
        runner = _tool("bun" if pm == "bun" else (pm or "npm"), wsl=bool(wsl))
        for script in ("dev", "start", "serve", "preview"):
            if script in scripts:
                run_cmd = [runner, "run", script]
                break
        install_cmds = [[_tool(pm or "npm", wsl=bool(wsl)), "install"]]
    elif stack == "python":
        pyproject = read_toml(path / "pyproject.toml")
        name = (pyproject.get("project") or {}).get("name") or name
        if (path / "requirements.txt").exists():
            try:
                requirements = (path / "requirements.txt").read_text(encoding="utf-8", errors="replace")
                for line in requirements.splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key = re.split(r"[<>=!~ ]", line, maxsplit=1)[0].strip().lower()
                        deps[key] = line
            except OSError:
                pass
        py = python_bin(path, wsl=bool(wsl))
        if venv_python(path) is None:
            if wsl:
                install_cmds.append(["python3", "-m", "venv", ".venv"])
                py = ".venv/bin/python"
            else:
                install_cmds.append([sys.executable, "-m", "venv", ".venv"])
                py = ".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python"
        pip = [py, "-m", "pip"]
        if (path / "requirements.txt").exists():
            install_cmds.append(pip + ["install", "-r", "requirements.txt"])
        elif (path / "pyproject.toml").exists():
            install_cmds.append(pip + ["install", "-e", "."])
    elif stack == "php":
        composer = read_json(path / "composer.json")
        name = composer.get("name") or name
        scripts = {k: str(v) for k, v in (composer.get("scripts") or {}).items()}
        deps = {**(composer.get("require") or {}), **(composer.get("require-dev") or {})}
        install_cmds = [[_tool("composer", wsl=bool(wsl)), "install"]]
    elif stack == "go":
        try:
            first = (path / "go.mod").read_text(encoding="utf-8", errors="replace").splitlines()[0]
            match = re.search(r"module\s+(\S+)", first)
            if match:
                name = match.group(1).split("/")[-1] or name
        except OSError:
            pass
        install_cmds = [[_tool("go", wsl=bool(wsl)), "mod", "download"]]
    elif stack == "rust":
        cargo = read_toml(path / "Cargo.toml")
        package = cargo.get("package") or {}
        name = package.get("name") or name
        install_cmds = [[_tool("cargo", wsl=bool(wsl)), "fetch"]]
    elif stack == "dotnet":
        install_cmds = [[_tool("dotnet", wsl=bool(wsl)), "restore"]]

    framework = detect_framework(stack, path, deps)

    if run_cmd is None:
        if stack == "python":
            py = python_bin(path, wsl=bool(wsl))
            if (path / "manage.py").exists():
                run_cmd = [py, "manage.py", "runserver"]
            elif framework == "fastapi":
                module = find_python_app(path, "FastAPI(") or "main"
                run_cmd = [py, "-m", "uvicorn", f"{module}:app", "--reload"]
            elif framework == "flask":
                module = find_python_app(path, "Flask(") or "app"
                run_cmd = [py, "-m", "flask", "--app", module, "run"]
            elif framework == "streamlit":
                entry = next((p.name for p in (path / "app.py", path / "main.py", path / "streamlit_app.py") if p.exists()), "app.py")
                run_cmd = [py, "-m", "streamlit", "run", entry]
            elif (path / "main.py").exists():
                run_cmd = [py, "main.py"]
            else:
                py_files = [
                    item
                    for item in sorted(path.glob("*.py"))
                    if item.name not in ("setup.py", "conftest.py")
                ]
                if len(py_files) == 1:
                    run_cmd = [py, py_files[0].name]
        elif stack == "go":
            run_cmd = [_tool("go", wsl=bool(wsl)), "run", "."]
        elif stack == "rust":
            run_cmd = [_tool("cargo", wsl=bool(wsl)), "run"]
        elif stack == "php":
            if (path / "artisan").exists():
                run_cmd = [_tool("php", wsl=bool(wsl)), "artisan", "serve"]
            else:
                run_cmd = [_tool("php", wsl=bool(wsl)), "-S", "127.0.0.1:8000"]
        elif stack == "dotnet":
            run_cmd = [_tool("dotnet", wsl=bool(wsl)), "run"]
        elif stack == "static":
            run_cmd = [python_bin(path, wsl=bool(wsl)), "-m", "http.server"]

    port = None
    if env.get("PORT", "").isdigit():
        port = int(env["PORT"])
    port = port or script_port(scripts) or DEFAULT_PORTS.get(framework)
    override = load_overrides().get(str(path))
    if override:
        port = override

    if port and run_cmd:
        run_cmd = _with_port(run_cmd, framework, port)

    if wsl:
        if run_cmd:
            run_cmd = system.wsl_wrap(str(path), run_cmd)
        install_cmds = [wrapped for cmd in install_cmds if (wrapped := system.wsl_wrap(str(path), cmd))]

    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = 0.0

    return Project(
        id=project_id(path),
        name=name,
        path=str(path),
        stack=stack,
        framework=framework,
        markers=markers,
        scripts=scripts,
        run_cmd=run_cmd,
        install_cmds=install_cmds,
        port=port,
        pm=pm,
        wsl=wsl,
        group=Path(path).parent.name,
        mtime=mtime,
    )


def _with_port(cmd: list[str], framework: str, port: int) -> list[str]:
    if framework == "django":
        return cmd + [f"127.0.0.1:{port}"]
    if framework in ("fastapi", "flask"):
        return cmd + ["--port", str(port)]
    if framework in ("laravel", "php"):
        if "artisan" in cmd:
            return cmd + [f"--port={port}"]
        return [part.replace(":8000", f":{port}") for part in cmd]
    if framework == "static":
        return cmd + [str(port)]
    return cmd


def find_python_app(path: Path, needle: str) -> str | None:
    for file in sorted(path.glob("*.py")):
        try:
            if needle in file.read_text(encoding="utf-8", errors="replace"):
                return file.stem
        except OSError:
            continue
    return None


def discover(root: str | Path, max_depth: int = 3) -> list[Project]:
    root = Path(root).expanduser()
    try:
        root = root.resolve()
    except OSError:
        return []
    projects: list[Project] = []
    if not root.exists():
        return projects

    for dirpath, dirnames, _ in os.walk(root):
        current = Path(dirpath)
        try:
            depth = len(current.relative_to(root).parts)
        except ValueError:
            depth = 0
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS and not d.startswith("."))
        if depth >= max_depth:
            dirnames[:] = []
        project = build_project(current)
        if project:
            projects.append(project)
            dirnames[:] = []
    return sorted(projects, key=lambda item: item.name.lower())


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.2)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def check_deps(project: Project) -> dict:
    path = Path(project.path)
    if project.stack == "node":
        if (path / "node_modules").is_dir():
            return {"status": "ok", "detail": "node_modules present"}
        return {"status": "missing", "detail": f"run {project.pm or 'npm'} install"}
    if project.stack == "python":
        if venv_python(path):
            return {"status": "ok", "detail": "virtualenv present"}
        return {"status": "missing", "detail": "no .venv — create one"}
    if project.stack == "php":
        if (path / "vendor").is_dir():
            return {"status": "ok", "detail": "vendor present"}
        return {"status": "missing", "detail": "run composer install"}
    return {"status": "unknown", "detail": ""}


def check_env(project: Project) -> dict:
    path = Path(project.path)
    env_file = path / ".env"
    example = find_env_example(path)
    has_env = env_file.exists()
    if not has_env and example is None:
        return {"status": "unknown", "detail": "", "missing_keys": []}
    if not has_env:
        return {"status": "missing", "detail": "no .env", "missing_keys": sorted(parse_env(example))}
    if example is None:
        return {"status": "ok", "detail": ".env present", "missing_keys": []}
    expected = set(parse_env(example))
    actual = set(parse_env(env_file))
    missing = sorted(expected - actual)
    if missing:
        return {"status": "partial", "detail": f"{len(missing)} keys missing", "missing_keys": missing}
    return {"status": "ok", "detail": ".env complete", "missing_keys": []}


def check_port(project: Project) -> dict:
    if not project.port:
        return {"status": "unknown", "detail": "", "port": None, "owner": None}
    owner = system.port_owner(project.port)
    busy = bool(owner)
    detail = f"port {project.port} is free"
    if busy:
        who = owner.get("process") or "unknown"
        detail = f"port {project.port} held by {who}"
    return {"status": "busy" if busy else "free", "detail": detail, "port": project.port, "owner": owner}


_GIT_CACHE: dict[str, tuple[float, dict | None]] = {}


def check_git(project: Project) -> dict | None:
    cached = _GIT_CACHE.get(project.path)
    if cached and time.time() - cached[0] < 60:
        return cached[1]
    result = _check_git_uncached(project)
    _GIT_CACHE[project.path] = (time.time(), result)
    return result


def _check_git_uncached(project: Project) -> dict | None:
    path = project.path
    try:
        inside = subprocess.run(
            ["git", "-C", path, "rev-parse", "--is-inside-work-tree"],
            capture_output=True, text=True, timeout=4,
        )
        if inside.returncode != 0 or inside.stdout.strip() != "true":
            return None
        last = subprocess.run(
            ["git", "-C", path, "log", "-1", "--format=%cI"],
            capture_output=True, text=True, timeout=4,
        )
        branch = subprocess.run(
            ["git", "-C", path, "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True, text=True, timeout=4,
        )
        status = subprocess.run(
            ["git", "-C", path, "status", "--porcelain"],
            capture_output=True, text=True, timeout=4,
        )
        dirty = len([line for line in status.stdout.splitlines() if line.strip()])
        return {
            "last_commit": last.stdout.strip() or None,
            "branch": branch.stdout.strip() or None,
            "dirty": dirty,
        }
    except (OSError, subprocess.SubprocessError):
        return None


DB_PATTERNS = (
    ("postgres", re.compile(r"postgres(?:ql)?://", re.I)),
    ("mysql", re.compile(r"mysql://", re.I)),
    ("mongo", re.compile(r"mongodb://", re.I)),
    ("redis", re.compile(r"redis://", re.I)),
    ("sqlite", re.compile(r"sqlite:///|\.sqlite3?\b", re.I)),
)


def check_db(project: Project) -> list[dict]:
    path = Path(project.path)
    haystack = ""
    for name in (".env", ".env.example", "docker-compose.yml", "docker-compose.yaml"):
        file = path / name
        if file.exists():
            try:
                haystack += file.read_text(encoding="utf-8", errors="replace") + "\n"
            except OSError:
                pass
    found: list[dict] = []
    seen: set[str] = set()
    for kind, pattern in DB_PATTERNS:
        if pattern.search(haystack) and kind not in seen:
            seen.add(kind)
            found.append({"kind": kind, "detail": ""})
    if not found:
        for candidate in list(path.glob("*.sqlite")) + list(path.glob("*.sqlite3")) + list(path.glob("*.db")):
            found.append({"kind": "sqlite", "detail": candidate.name})
            break
    return found


def evaluate(project: Project) -> dict:
    deps = check_deps(project)
    env = check_env(project)
    port = check_port(project)
    git = check_git(project)
    db = check_db(project)
    runtime = system.check_runtime(project.stack, Path(project.path))
    secrets = system.check_secrets(project.path)

    if deps["status"] == "missing" or env["status"] == "missing":
        status = "needs-setup"
    elif port["status"] == "busy":
        status = "port-busy"
    elif deps["status"] == "ok":
        status = "ready"
    else:
        status = "unknown"

    return {
        "deps": deps, "env": env, "port": port, "git": git, "db": db,
        "runtime": runtime, "secrets": secrets, "status": status,
    }


def payload(project: Project) -> dict:
    data = project.to_dict()
    data["checks"] = evaluate(project)
    return data
