[Uploading GITHUB.md…]()
# Project Shelf — GitHub copy (English)

Everything below is ready to paste. Repository name: `project-shelf`.

---

## Repository settings

**About (short description):**

```
Local dashboard for all your projects: detect the stack, check health, fix setup, run with one click. Windows-first, no cloud.
```

**Topics:**

```
windows  developer-tools  local-first  project-manager  devtools  python  fastapi  wsl  vibe-coding  self-hosted
```

**Website:** leave empty for now.

---

## Long description (for the README intro or a pinned post)

Project Shelf is a local app for people who have too many projects on one machine.

Vibe coding made project sprawl normal. There are forty folders in `~/projects`, half of them do not
start, nobody remembers what runs what, and every IDE only knows the workspace you opened. Docker
Desktop shows containers. Env managers show stacks. Nothing answers the only question that matters:
what is this folder, does it still work, and why not?

Project Shelf scans the folder where your projects live, detects the stack, checks the boring things
that break runs, fixes what it can, and starts any project with one click. It runs on
`127.0.0.1`, has no accounts, no telemetry and no cloud.

---

## What is new in 0.2.0

- One-click **Fix**: creates `.env` from `.env.example`, installs dependencies with live logs, and
  moves a non-Node project off a busy port.
- **Package manager detection**: npm, pnpm, yarn, bun — from the lockfile, not guesswork.
- **Runtime checks**: Node and Python versions against `engines`, `.nvmrc` and `.python-version`.
- **Ports panel**: every listening port with process, PID, owning project and a Kill button.
- **Secrets check**: `.env` tracked by git, `.env` missing from `.gitignore`, API keys in tracked
  files. Findings are shown without ever printing the secret.
- **Disk usage** per project and a safe cache clean for `node_modules`, `.venv`, `.next`, `dist`,
  `target`.
- **Run groups**: start or stop every project in a folder with one button, backends first. Order can
  be pinned in `.shelf-group.json`.
- **Background sessions**: running projects are restored after a restart; startup at login is a
  toggle.
- **Optional tray icon**: `pip install -r requirements-tray.txt`, then `python run.py --tray`.
- **WSL projects**: paths under `\\wsl.localhost\...` are detected and run through `wsl.exe`.
- **Bottom panels**: Needs attention, Activity, This machine, Recently changed.

---

## Feature list

- Finds projects up to three levels deep and skips `node_modules`, `.venv`, `dist`, `target`.
- Detects Node (Next, Vite, Astro, Remix, Svelte, Express), Python (Django, FastAPI, Flask,
  Streamlit), Go, Rust, PHP (Laravel), .NET and static sites.
- Checks dependencies, `.env` against the example, port ownership, git branch and dirty files,
  database in use, runtime versions, committed secrets and cache sizes.
- Runs the dev server, streams logs, catches the URL, opens it in the browser, and kills the whole
  process tree on stop.
- Lists every listening port with a kill button.
- Starts and stops a whole folder as a group.
- Restores running sessions after a restart and can start at login.
- Detects and runs WSL projects on Windows.
- Stays local: `127.0.0.1`, no accounts, no telemetry, no cloud.

---

## Install

Requires Python 3.11+ and the toolchains the projects already use.

```powershell
pip install -r requirements.txt
python run.py
```

or double-click `start.cmd` on Windows. It opens `http://127.0.0.1:8765`; point the field at the
projects folder and press Rescan.

Linux and macOS use the same commands with `python3`.

Optional tray icon:

```
pip install -r requirements-tray.txt
python run.py --tray
```

A portable `.exe` build is on the roadmap. Today it is a local Python app with a browser UI.

---

## How it works

- `shelf/core.py` walks folders, reads `package.json`, `pyproject.toml`, `requirements.txt`,
  `go.mod`, `Cargo.toml`, `composer.json` and `.env` files, and produces a project record with a run
  command and an install plan.
- `shelf/system.py` handles ports, disk sizes, secrets scanning, runtime checks, WSL, groups and
  autostart.
- `shelf/runner.py` starts commands, streams logs, extracts `localhost` URLs, kills process groups,
  remembers running sessions and runs fix jobs.
- `shelf/api.py` serves the JSON API and the static UI on `127.0.0.1:8765`.
- The UI is plain HTML/CSS/JS: no build step, no framework, no telemetry.
- State lives in `~/.shelf/` (port overrides and the list of running projects). Nothing else leaves
  the machine.

---

## Who it is for

- Vibe coders who generate dozens of projects with AI and lose track of them.
- Freelancers and small studios with one folder per client.
- Developers who jump between repositories and cannot remember what runs what.
- Anyone on Windows who works with WSL projects and local dev servers.

---

## Why it is different

Dev Home configures the machine; JetBrains Toolbox lists IDE projects; Docker Desktop shows
containers; FlyEnv and Laragon manage stacks; Portainer manages containers; witr traces a port or
process; Mole cleans system junk. None of them look at your folders and answer "what is this
project, is it healthy, and how do I run it".

Project Shelf is that missing layer: folder → project → health → run.

---

## Roadmap

- Local databases without Docker (Postgres, MySQL, Redis, SQLite) with one button.
- Portable `.exe` via PyInstaller.
- Monorepo workspaces with sub-apps.
- Manual run-command override saved per project (`.shelf.json`).
- Team templates and shared project lists (paid, later).

---

## License

MIT. See `LICENSE`.

---

## Launch posts

### Show HN

Title:

```
Show HN: Project Shelf – every local project on one screen, one click to run
```

Body:

```
I build a lot of small projects with AI and end up with dozens of folders: half of them don't
start, nobody remembers what runs what, and every IDE only knows the workspace you opened.

Project Shelf is a local app that scans the folder where your projects live, detects the stack
(Next, Vite, Astro, Django, FastAPI, Flask, Go, Rust, PHP, .NET, static), and shows the real state:
dependencies installed, .env complete against .env.example, port free and who holds it, git status,
database, runtime version, secrets committed to git, cache sizes.

From there: Run starts the dev server with live logs and finds the URL. Fix creates .env, installs
dependencies, and moves the project off a busy port. Ports shows everything listening and lets you
kill it. Groups start a whole folder, backend first. Sessions survive a restart, startup at login
is a toggle.

Everything is local: 127.0.0.1, no accounts, no telemetry. MIT, Python + FastAPI + plain JS, no
build step. Windows is the main target (including WSL paths); Linux and macOS work too.

Repo: <link>
```

### Reddit

Title:

```
I built a local dashboard for people with 40 half-broken projects on their machine
```

Body: the Show HN body above, plus:

```
Screenshots in the repo. Free and MIT. Happy to answer anything about stack detection or WSL.
```

### X / Twitter

```
40 projects on your machine. Half don't start. Nobody knows what runs what.

Project Shelf: scan a folder, see health, fix .env and deps, run with one click. Local, no cloud.

MIT, Windows-first, WSL aware.
<link>
```

### LinkedIn

```
Most developers and vibe coders have the same problem: dozens of local projects, half of them
broken, and no single place that says what each one is and how to run it.

Project Shelf scans your projects folder, detects the stack, checks dependencies, .env, ports,
runtime versions and committed secrets, and starts any project with one click. It can fix the
boring part: create .env, install dependencies, move off a busy port. It also shows every listening
port with a kill button, cleans caches, starts a whole folder as a group, restores sessions after a
restart and runs WSL projects on Windows.

Local only. No accounts, no telemetry. Free, MIT.
```

### Product Hunt

Tagline:

```
Every local project on one screen. One click to run.
```

Description:

```
Project Shelf finds all your projects, checks what is broken, fixes .env and dependencies, shows
ports and cache sizes, and runs any project with one click. Windows-first, WSL aware, local only.
```

---

## First commit

```
git init
git add .
git commit -m "0.2.0: local project dashboard with fix, ports, groups, WSL and secrets checks"
```

---

## Screenshot captions

- `screenshots/dashboard.png` — all projects on one screen: stack, status, runtime warnings, secrets and disk
  chips, bottom panels for attention, activity, machine and recent changes.
- `screenshots/running.png` — a Flask project started with one click, live logs and an Open button.
- `screenshots/ports.png` — every listening port with process, PID, owning project and a kill button.
- `screenshots/launched-app.png` — the app that Project Shelf started.
