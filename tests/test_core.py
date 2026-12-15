import json
import socket
from pathlib import Path

from shelf.core import build_project, check_env, discover, port_in_use


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_node_next_detected(tmp_path: Path) -> None:
    write(
        tmp_path / "package.json",
        json.dumps(
            {
                "name": "demo-web",
                "scripts": {"dev": "next dev"},
                "dependencies": {"next": "14.2.0", "react": "18.3.0"},
            }
        ),
    )
    project = build_project(tmp_path)
    assert project is not None
    assert project.stack == "node"
    assert project.framework == "next"
    assert project.name == "demo-web"
    assert project.run_cmd is not None
    assert project.run_cmd[0].endswith(("npm", "npm.cmd"))
    assert project.run_cmd[1:] == ["run", "dev"]
    assert project.port == 3000


def test_django_detected(tmp_path: Path) -> None:
    write(tmp_path / "manage.py", "#!/usr/bin/env python\n")
    write(tmp_path / "requirements.txt", "Django==5.0\npsycopg[binary]==3.2\n")
    project = build_project(tmp_path)
    assert project is not None
    assert project.stack == "python"
    assert project.framework == "django"
    assert project.run_cmd is not None
    assert "manage.py" in project.run_cmd
    assert project.run_cmd[-1] == "127.0.0.1:8000"


def test_fastapi_detected(tmp_path: Path) -> None:
    write(tmp_path / "main.py", "from fastapi import FastAPI\napp = FastAPI()\n")
    write(tmp_path / "requirements.txt", "fastapi==0.115\nuvicorn==0.30\n")
    project = build_project(tmp_path)
    assert project is not None
    assert project.framework == "fastapi"
    assert project.run_cmd is not None
    assert "uvicorn" in project.run_cmd
    assert "main:app" in project.run_cmd


def test_env_reports_missing_keys(tmp_path: Path) -> None:
    write(tmp_path / "package.json", json.dumps({"name": "x", "scripts": {"dev": "vite"}}))
    write(tmp_path / ".env.example", "API_URL=\nSECRET_KEY=\nPORT=5173\n")
    write(tmp_path / ".env", "API_URL=https://example.com\nPORT=5173\n")
    project = build_project(tmp_path)
    assert project is not None
    env = check_env(project)
    assert env["status"] == "partial"
    assert env["missing_keys"] == ["SECRET_KEY"]


def test_env_missing_file(tmp_path: Path) -> None:
    write(tmp_path / "index.html", "<h1>hi</h1>")
    write(tmp_path / ".env.example", "A=1\nB=2\n")
    project = build_project(tmp_path)
    assert project is not None
    env = check_env(project)
    assert env["status"] == "missing"
    assert env["missing_keys"] == ["A", "B"]


def test_discover_skips_node_modules_and_nested(tmp_path: Path) -> None:
    write(tmp_path / "apps" / "web" / "package.json", json.dumps({"name": "web"}))
    write(tmp_path / "apps" / "api" / "requirements.txt", "flask\n")
    write(tmp_path / "apps" / "web" / "node_modules" / "lib" / "package.json", "{}")
    write(tmp_path / "apps" / "web" / "src" / "package.json", "{}")
    projects = discover(tmp_path)
    names = sorted(project.name for project in projects)
    assert names == ["api", "web"]


def test_static_site(tmp_path: Path) -> None:
    write(tmp_path / "index.html", "<h1>static</h1>")
    project = build_project(tmp_path)
    assert project is not None
    assert project.stack == "static"
    assert project.run_cmd is not None
    assert "http.server" in project.run_cmd


def test_port_in_use() -> None:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    try:
        assert port_in_use(port) is True
    finally:
        server.close()
    assert port_in_use(port) is False
