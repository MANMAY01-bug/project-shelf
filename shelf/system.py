"""System helpers: ports, disk usage, secrets, runtimes, WSL, groups, autostart."""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

CACHE: dict[str, tuple[float, object]] = {}

HEAVY_DIRS = (
    "node_modules", ".next", ".nuxt", ".output", "dist", "build", ".turbo",
    ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache",
    "target", "vendor", "coverage", ".cache",
)

SECRET_PATTERNS = (
    ("OpenAI key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}")),
    ("Private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
)

TEXT_EXT = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".json", ".env", ".yml", ".yaml",
    ".toml", ".ini", ".cfg", ".conf", ".md", ".txt", ".php", ".rb", ".go",
    ".rs", ".java", ".cs", ".sh", ".ps1", ".sql", ".html", ".css",
}


def cached(key: str, ttl: float, producer):
    hit = CACHE.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    value = producer()
    CACHE[key] = (time.time(), value)
    return value


def clear_cache(prefix: str = "") -> None:
    for key in [k for k in CACHE if k.startswith(prefix)]:
        CACHE.pop(key, None)


# ---------------------------------------------------------------- ports


def _port_rows() -> list[dict]:
    rows: list[dict] = []
    if os.name == "nt":
        try:
            out = subprocess.run(
                ["netstat", "-ano"], capture_output=True, text=True, timeout=8
            ).stdout
            for line in out.splitlines():
                parts = line.split()
                if len(parts) < 5 or parts[3].upper() != "LISTENING":
                    continue
                local = parts[1]
                port = local.rsplit(":", 1)[-1]
                if port.isdigit():
                    rows.append({"port": int(port), "pid": int(parts[4]), "process": None})
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    else:
        try:
            out = subprocess.run(
                ["ss", "-lntp"], capture_output=True, text=True, timeout=8
            ).stdout
            for line in out.splitlines()[1:]:
                parts = line.split()
                if len(parts) < 4:
                    continue
                port = parts[3].rsplit(":", 1)[-1]
                if not port.isdigit():
                    continue
                match = re.search(r'users:\(\("([^"]+)",pid=(\d+)', line)
                rows.append(
                    {
                        "port": int(port),
                        "pid": int(match.group(2)) if match else None,
                        "process": match.group(1) if match else None,
                    }
                )
        except (OSError, subprocess.SubprocessError):
            pass
    seen: set[int] = set()
    unique = []
    for row in sorted(rows, key=lambda item: item["port"]):
        if row["port"] in seen:
            continue
        seen.add(row["port"])
        unique.append(row)
    return unique


def list_ports() -> list[dict]:
    return cached("ports", 4.0, _port_rows)


def port_owner(port: int) -> dict | None:
    for row in list_ports():
        if row["port"] == port:
            return row
    return None


def kill_pid(pid: int) -> bool:
    if not pid or pid == os.getpid():
        return False
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/PID", str(pid)], capture_output=True, timeout=10
            )
        else:
            os.kill(pid, signal.SIGKILL)
        clear_cache("ports")
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def free_port(start: int, limit: int = 65535) -> int:
    for port in range(start, min(start + 200, limit)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.1)
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start + 1


# ---------------------------------------------------------------- disk


def dir_size(path: Path, budget: float = 3.0) -> int:
    total = 0
    started = time.time()
    stack = [str(path)]
    while stack and time.time() - started < budget:
        current = stack.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    stack.append(entry.path)
                elif entry.is_file(follow_symlinks=False):
                    total += entry.stat(follow_symlinks=False).st_size
            except OSError:
                continue
    return total


def disk_report(project_path: str, ttl: float = 600.0) -> dict:
    def produce() -> dict:
        base = Path(project_path)
        items = []
        for name in HEAVY_DIRS:
            target = base / name
            if target.is_dir():
                size = dir_size(target)
                if size > 0:
                    items.append({"name": name, "size": size})
        items.sort(key=lambda item: item["size"], reverse=True)
        return {
            "items": items,
            "cleanable": sum(item["size"] for item in items),
        }

    return cached(f"disk:{project_path}", ttl, produce)


def clean_dirs(project_path: str, names: list[str]) -> dict:
    base = Path(project_path).resolve()
    removed, freed = [], 0
    for name in names:
        if name not in HEAVY_DIRS:
            continue
        target = (base / name).resolve()
        if base not in target.parents or not target.is_dir():
            continue
        size = dir_size(target, budget=2.0)
        try:
            shutil.rmtree(target)
        except OSError:
            continue
        removed.append(name)
        freed += size
    clear_cache(f"disk:{project_path}")
    return {"removed": removed, "freed": freed}


# ---------------------------------------------------------------- secrets


def _git(path: str, *args: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(
            ["git", "-C", path, *args], capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.SubprocessError):
        return None


def check_secrets(project_path: str, ttl: float = 120.0) -> dict | None:
    def produce() -> dict | None:
        inside = _git(project_path, "rev-parse", "--is-inside-work-tree")
        if not inside or inside.returncode != 0:
            return None
        findings: list[dict] = []
        tracked_env = _git(project_path, "ls-files", "--error-unmatch", ".env")
        env_tracked = bool(tracked_env and tracked_env.returncode == 0)
        if env_tracked:
            findings.append({"file": ".env", "kind": "tracked by git"})

        ignore = Path(project_path) / ".gitignore"
        env_exists = (Path(project_path) / ".env").exists()
        ignored = False
        if ignore.exists():
            try:
                lines = ignore.read_text(encoding="utf-8", errors="replace").splitlines()
                ignored = any(line.strip() in (".env", "*.env", ".env*") for line in lines)
            except OSError:
                pass
        if env_exists and not ignored and not env_tracked:
            findings.append({"file": ".env", "kind": "not in .gitignore"})

        files = _git(project_path, "ls-files", "-z")
        if files and files.returncode == 0:
            names = [name for name in files.stdout.split("\0") if name][:400]
            for name in names:
                candidate = Path(project_path) / name
                if candidate.suffix.lower() not in TEXT_EXT:
                    continue
                try:
                    if candidate.stat().st_size > 200_000:
                        continue
                    text = candidate.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                for kind, pattern in SECRET_PATTERNS:
                    if pattern.search(text):
                        findings.append({"file": name, "kind": kind})
                        break
        if not findings:
            return {"status": "ok", "findings": []}
        danger = env_tracked or any(item["kind"] not in ("not in .gitignore",) for item in findings)
        return {"status": "danger" if danger else "warn", "findings": findings[:20]}

    return cached(f"secrets:{project_path}", ttl, produce)


# ---------------------------------------------------------------- runtime


def node_version() -> str | None:
    def produce() -> str | None:
        try:
            out = subprocess.run(
                ["node", "--version"], capture_output=True, text=True, timeout=5
            ).stdout.strip()
            return out.lstrip("v") or None
        except (OSError, subprocess.SubprocessError):
            return None

    return cached("node-version", 300.0, produce)


def _first_number(text: str | None) -> str | None:
    if not text:
        return None
    match = re.search(r"(\d+)(?:\.(\d+))?", text)
    if not match:
        return None
    return match.group(1) + (f".{match.group(2)}" if match.group(2) else "")


def _version_tuple(text: str) -> tuple[int, int]:
    parts = re.findall(r"\d+", text)
    major = int(parts[0]) if parts else 0
    minor = int(parts[1]) if len(parts) > 1 else 0
    return major, minor


def _version_ok(required: str, installed: str | None) -> bool:
    if not installed:
        return False
    match = re.match(r"\s*(>=|<=|==|~=|>|<)?\s*(\d+)(?:\.(\d+))?", required)
    if not match:
        return True
    operator, major, minor = match.group(1), int(match.group(2)), match.group(3)
    have = _version_tuple(installed)
    want = (major, int(minor) if minor is not None else 0)
    if operator in (">=", "~="):
        return have >= want
    if operator == ">":
        return have > want
    if operator == "<=":
        return have <= want
    if operator == "<":
        return have < want
    if operator == "==":
        return have == want if minor is not None else have[0] == want[0]
    if minor is not None:
        return have[:2] == want
    return have[0] == want[0]


def check_runtime(stack: str, path: Path) -> dict | None:
    if stack == "node":
        required = None
        nvmrc = path / ".nvmrc"
        node_version_file = path / ".node-version"
        if nvmrc.exists():
            required = nvmrc.read_text(encoding="utf-8", errors="replace").strip()
        elif node_version_file.exists():
            required = node_version_file.read_text(encoding="utf-8", errors="replace").strip()
        else:
            package = path / "package.json"
            if package.exists():
                try:
                    data = json.loads(package.read_text(encoding="utf-8", errors="replace"))
                    required = (data.get("engines") or {}).get("node")
                except (OSError, json.JSONDecodeError):
                    pass
        installed = node_version()
        if not required:
            return {"runtime": "node", "required": None, "installed": installed, "ok": True}
        ok = _version_ok(required, installed)
        return {"runtime": "node", "required": required, "installed": installed, "ok": ok}
    if stack == "python":
        required = None
        version_file = path / ".python-version"
        if version_file.exists():
            required = version_file.read_text(encoding="utf-8", errors="replace").strip()
        else:
            pyproject = path / "pyproject.toml"
            if pyproject.exists():
                try:
                    text = pyproject.read_text(encoding="utf-8", errors="replace")
                    match = re.search(r'requires-python\s*=\s*"([^"]+)"', text)
                    if match:
                        required = match.group(1)
                except OSError:
                    pass
        installed = f"{sys.version_info.major}.{sys.version_info.minor}"
        if not required:
            return {"runtime": "python", "required": None, "installed": installed, "ok": True}
        ok = _version_ok(required, installed)
        return {"runtime": "python", "required": required, "installed": installed, "ok": ok}
    return None


# ---------------------------------------------------------------- WSL


def wsl_distros() -> list[str]:
    if os.name != "nt" or not shutil.which("wsl.exe"):
        return []

    def produce() -> list[str]:
        try:
            out = subprocess.run(
                ["wsl.exe", "-l", "-q"], capture_output=True, timeout=10
            ).stdout
            text = out.decode("utf-16le", errors="ignore") or out.decode(errors="ignore")
            return [line.strip().strip("\x00") for line in text.splitlines() if line.strip().strip("\x00")]
        except (OSError, subprocess.SubprocessError):
            return []

    return cached("wsl-distros", 60.0, produce)


def wsl_parts(path: str) -> tuple[str, str] | None:
    normalized = path.replace("/", "\\")
    for prefix in ("\\\\wsl.localhost\\", "\\\\wsl$\\"):
        if normalized.startswith(prefix):
            rest = normalized[len(prefix):]
            distro, _, tail = rest.partition("\\")
            if distro:
                return distro, "/" + tail.replace("\\", "/")
    return None


def is_wsl_path(path: str) -> bool:
    return wsl_parts(path) is not None


def wsl_wrap(path: str, command: list[str]) -> list[str] | None:
    parts = wsl_parts(path)
    if not parts:
        return None
    distro, linux_path = parts
    inner = f"cd {shlex_quote(linux_path)} && " + " ".join(shlex_quote(part) for part in command)
    return ["wsl.exe", "-d", distro, "--", "bash", "-lc", inner]


def shlex_quote(value: str) -> str:
    return "'" + value.replace("'", "'\\''") + "'"


# ---------------------------------------------------------------- groups


def group_order(group_path: str, names: list[str]) -> list[str]:
    config = Path(group_path) / ".shelf-group.json"
    if config.exists():
        try:
            data = json.loads(config.read_text(encoding="utf-8"))
            order = [name for name in data.get("order", []) if name in names]
            if order:
                return order + [name for name in names if name not in order]
        except (OSError, json.JSONDecodeError):
            pass
    return names


def build_groups(projects: list) -> list[dict]:
    buckets: dict[str, list] = {}
    for project in projects:
        buckets.setdefault(str(Path(project.path).parent), []).append(project)
    groups = []
    for parent, items in buckets.items():
        if len(items) < 2:
            continue
        names = [item.name for item in items]
        ordered = group_order(parent, names)
        by_name = {item.name: item for item in items}
        stack_rank = {"python": 0, "php": 0, "go": 0, "rust": 0, "node": 1, "static": 2}
        ordered = sorted(
            ordered,
            key=lambda name: (
                ordered.index(name) if config_exists(parent) else stack_rank.get(by_name[name].stack, 3),
                name.lower(),
            ),
        )
        groups.append(
            {
                "name": Path(parent).name,
                "path": parent,
                "projects": [by_name[name].id for name in ordered],
            }
        )
    return groups


def config_exists(group_path: str) -> bool:
    return (Path(group_path) / ".shelf-group.json").exists()


# ---------------------------------------------------------------- autostart


def autostart_path() -> Path | None:
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if not appdata:
            return None
        return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Project Shelf.cmd"
    return Path.home() / ".config" / "autostart" / "project-shelf.desktop"


def autostart_status() -> dict:
    target = autostart_path()
    return {"supported": target is not None, "enabled": bool(target and target.exists()), "path": str(target) if target else None}


def set_autostart(enabled: bool, app_dir: str, python_exe: str) -> dict:
    target = autostart_path()
    if target is None:
        return {"ok": False, "error": "unsupported platform"}
    if not enabled:
        try:
            target.unlink()
        except OSError:
            pass
        return {"ok": True, "enabled": False}
    target.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        content = f'@echo off\r\ncd /d "{app_dir}"\r\nstart "" "{python_exe}" run.py\r\n'
    else:
        content = (
            "[Desktop Entry]\nType=Application\nName=Project Shelf\n"
            f"Exec={python_exe} {app_dir}/run.py\nPath={app_dir}\n"
            "X-GNOME-Autostart-enabled=true\n"
        )
    target.write_text(content, encoding="utf-8")
    return {"ok": True, "enabled": True}
