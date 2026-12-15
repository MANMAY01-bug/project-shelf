import json
import subprocess
from pathlib import Path

from shelf import system
from shelf.core import build_project, discover


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_pnpm_detected(tmp_path: Path) -> None:
    write(tmp_path / "package.json", json.dumps({"name": "shop", "scripts": {"dev": "vite"}}))
    write(tmp_path / "pnpm-lock.yaml", "lockfileVersion: 9\n")
    project = build_project(tmp_path)
    assert project is not None
    assert project.pm == "pnpm"
    assert project.run_cmd is not None
    assert "pnpm" in project.run_cmd[0]


def test_python_install_creates_venv(tmp_path: Path) -> None:
    write(tmp_path / "requirements.txt", "flask\n")
    project = build_project(tmp_path)
    assert project is not None
    assert project.install_cmds
    assert "-m" in project.install_cmds[0]
    assert "venv" in project.install_cmds[0]


def test_python_single_script_runs(tmp_path: Path) -> None:
    write(tmp_path / "requirements.txt", "requests\n")
    write(tmp_path / "scraper.py", "print('scrape')\n")
    project = build_project(tmp_path)
    assert project is not None
    assert project.run_cmd is not None
    assert project.run_cmd[-1] == "scraper.py"


def test_secrets_flags_tracked_env(tmp_path: Path) -> None:
    write(tmp_path / ".env", "SECRET_KEY=super-secret\n")
    write(tmp_path / "app.py", "print('hello')\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"],
        cwd=tmp_path,
        check=True,
    )
    result = system.check_secrets(str(tmp_path))
    assert result is not None
    assert result["status"] == "danger"
    assert any(item["file"] == ".env" for item in result["findings"])


def test_secrets_clean_repo(tmp_path: Path) -> None:
    write(tmp_path / ".gitignore", ".env\n")
    write(tmp_path / ".env", "SECRET_KEY=super-secret\n")
    write(tmp_path / "app.py", "print('hello')\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"],
        cwd=tmp_path,
        check=True,
    )
    result = system.check_secrets(str(tmp_path))
    assert result is not None
    assert result["status"] == "ok"


def test_disk_report_counts_heavy_dirs(tmp_path: Path) -> None:
    write(tmp_path / "node_modules" / "pkg" / "index.js", "x" * 2048)
    report = system.disk_report(str(tmp_path))
    assert report["cleanable"] >= 2048
    assert report["items"][0]["name"] == "node_modules"


def test_groups_put_backend_first(tmp_path: Path) -> None:
    write(tmp_path / "api" / "requirements.txt", "flask\n")
    write(tmp_path / "web" / "package.json", json.dumps({"name": "web", "scripts": {"dev": "vite"}}))
    projects = discover(tmp_path)
    groups = system.build_groups(projects)
    assert len(groups) == 1
    names = [project_id for project_id in groups[0]["projects"]]
    by_id = {project.id: project.name for project in projects}
    assert by_id[names[0]] == "api"


def test_node_runtime_mismatch(tmp_path: Path) -> None:
    if system.node_version() is None:
        return
    write(tmp_path / "package.json", json.dumps({"name": "x", "engines": {"node": ">=18"}}))
    write(tmp_path / ".nvmrc", "18\n")
    project = build_project(tmp_path)
    assert project is not None
    runtime = system.check_runtime("node", tmp_path)
    assert runtime is not None
    assert runtime["required"] == "18"
    assert runtime["ok"] is False
