# Project Shelf

**Every project on your machine, on one screen. One click to run.**

Vibe coding made project sprawl normal: forty folders, half of them don't start, nobody remembers
what runs what. Your IDE knows one workspace. Docker Desktop knows containers. Env managers know
stacks. Nothing answers the only question that matters: *what is this folder, does it still work,
and why not?*

Project Shelf scans the folder where your projects live, detects the stack, checks the boring
things that break runs, fixes what it can, and starts any of them with one click.

```text
┌────────────────────────────────┐  ┌────────────────────────────────┐
│ storefront           next  npm │  │ scraper               python   │
│ ~/projects/storefront          │  │ ~/projects/scraper             │
│ ● needs setup                  │  │ ● ready                        │
│ DEPS missing  ENV missing      │  │ DEPS ok  ENV ok  PORT 8000     │
│ NODE 18 ≠ 20.19.2  PORT 3000   │  │ PYTHON 3.12 ≠ 3.13  DISK 14 MB  │
│ [ Run ] [ Fix ] [ Logs ]       │  │ [ Run ] [ Logs ] [ Clean ]     │
└────────────────────────────────┘  └────────────────────────────────┘
```

## Screenshots

| Main dashboard | Running project with live logs |
|---|---|
| ![Project Shelf dashboard](screenshots/dashboard.png) | ![Running Flask app in Project Shelf](screenshots/launched-app.png) |

| Open ports manager | App launched with one click |
|---|---|
| ![Open ports modal](screenshots/ports.png) | ![Flask demo app opened](screenshots/running.png) |

## What it does (v0.2, free)

- **Finds projects** — walks a folder up to three levels deep, skips `node_modules`, `.venv`,
  `dist`, `target` and friends.
- **Detects the stack** — Node (Next, Vite, Astro, Remix, Svelte, Express), Python (Django,
  FastAPI, Flask, Streamlit), Go, Rust, PHP (Laravel), .NET, plain static sites. Package manager is
  read from the lockfile: npm, pnpm, yarn or bun.
- **Checks health** — dependencies installed, `.env` complete against `.env.example`, port free and
  who holds it, git branch and dirty files, database in use, Node/Python version against
  `engines`/`.nvmrc`/`.python-version`.
- **Checks secrets** — `.env` committed to git, `.env` missing from `.gitignore`, API keys in
  tracked files. Findings are shown without ever printing the secret.
- **Fixes the boring part** — one click creates `.env` from the example, installs dependencies in
  the background with live logs, and moves a non-Node project off a busy port.
- **Runs it** — builds the right command, starts the dev server, streams logs, catches the URL and
  gives you an Open button. Stop kills the whole process tree.
- **Shows ports** — every listening port with process, PID, owning project and a Kill button.
- **Cleans caches** — size of `node_modules`, `.venv`, `.next`, `dist`, `target` per project and a
  safe delete with confirmation.
- **Groups** — start or stop every project in a folder with one button, backends first. Order can be
  pinned in `.shelf-group.json`.
- **Keeps running** — sessions are restored after a restart, and startup-at-login is one toggle.
- **WSL** — projects under `\\wsl.localhost\...` are detected and run through `wsl.exe`.
- **Stays local** — the server binds to `127.0.0.1`, no accounts, no telemetry, no cloud.

The bottom of the screen keeps the house in order: **Needs attention** (secrets, versions, missing
deps, busy ports), **Activity** (starts, stops, fixes), **This machine** (Node, Python, ports,
caches, startup, WSL) and **Recently changed**.

## Install (Windows)

Requires Python 3.11+ and the toolchains your projects already use.

```powershell
pip install -r requirements.txt
python run.py
```

or double-click `start.cmd`. It opens `http://127.0.0.1:8765` — point the field at your projects
folder and press Rescan.

On Linux/macOS the same commands work (`python3 run.py`).

Optional tray icon: `pip install -r requirements-tray.txt`, then `python run.py --tray`.

A portable `.exe` build (PyInstaller) is on the roadmap; today it is a local Python app with a
browser UI.

## How it works

- `shelf/core.py` walks folders, reads `package.json`, `pyproject.toml`, `requirements.txt`,
  `go.mod`, `Cargo.toml`, `composer.json`, `.env` files, and produces a project record with a run
  command and an install plan.
- `shelf/system.py` handles ports, disk sizes, secrets scanning, runtime checks, WSL, groups and
  autostart.
- `shelf/runner.py` starts commands, streams logs, extracts `localhost` URLs, kills process groups,
  remembers running sessions and runs fix jobs.
- `shelf/api.py` serves the JSON API and the static UI on `127.0.0.1:8765`.
- The UI is plain HTML/CSS/JS: no build step, no framework, no telemetry.

State lives in `~/.shelf/` (port overrides and the list of running projects). Nothing else leaves
the machine.

## WSL

Point the path field at a WSL folder, for example `\\wsl.localhost\Ubuntu\home\you\projects`.
Projects are detected through the same files and started with
`wsl.exe -d <distro> -- bash -lc "cd <path> && <command>"`.

## Status

`0.2.0`, free. Next: local databases without Docker, a packaged `.exe`, monorepo workspaces and a
manual run-command override for projects the detector gets wrong.

## License

MIT. See `LICENSE`.

## Contributing

Most useful right now: detection rules for stacks not covered yet (Laravel variants, .NET launch
profiles, monorepos), Windows testing on real messy folders, and WSL edge cases. Open an issue with
the folder shape and what the app guessed wrong.

<!-- ================= GITHUB TOPICS (add in About) =================
project-manager, dev-tools, developer-tools, local-development, local-first, dashboard, process-manager, port-manager, python, flask, nodejs, wsl, windows, linux, self-hosted, privacy, no-telemetry, vibe-coding, dev-environment, project-runner
================================================================= -->

<!-- ================= SEO KEYWORDS =================
project shelf, local project manager, developer dashboard, run multiple projects, dev server manager, port manager, kill process port, check env example, secrets scanner, git dirty check, node version check, python version check, wsl project runner, local dev tools, vibe coding tools, monorepo runner, start group of projects, clean node_modules caches, windows dev dashboard, linux dev dashboard, localhost dashboard, no telemetry, local first, self hosted, open source dev tool, python flask web ui, plain html js dashboard, process tree kill, startup at login.
================================================= -->
