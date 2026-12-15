# Тексты для GitHub

## About (короткое описание, вставить в поле Description)

```
Local dashboard for all your projects: detect the stack, check health, fix setup, run with one click. Windows-first, no cloud.
```

## Topics

```
windows  developer-tools  local-first  project-manager  devtools  python  fastapi  wsl  vibe-coding  self-hosted
```

## Release 0.2.0 — текст

### EN

```
0.2.0 — the free version

- One-click Fix: creates .env from .env.example, installs dependencies with live logs, moves non-Node projects off a busy port
- Package manager detection: npm, pnpm, yarn, bun
- Runtime checks: Node/Python version against engines, .nvmrc and .python-version
- Ports panel: who holds the port, PID, owning project, kill button
- Secrets check: .env tracked by git, missing from .gitignore, API keys in tracked files
- Disk usage per project and safe cache clean (node_modules, .venv, .next, dist, target)
- Run groups: start/stop all projects in a folder, backends first, order via .shelf-group.json
- Background sessions: restore after restart, startup at login
- Optional tray icon (`pip install -r requirements-tray.txt`, `python run.py --tray`)
- WSL projects: scan \\wsl.localhost paths and run through wsl.exe
- Bottom panels: Needs attention, Activity, This machine, Recently changed
- 16 tests, no telemetry, local only
```

### RU

```
0.2.0 — бесплатная версия

- Кнопка Fix: создаёт .env из примера, ставит зависимости с живыми логами, уводит не-Node проект с занятого порта
- Определение пакетного менеджера: npm, pnpm, yarn, bun
- Проверка версий Node/Python по engines, .nvmrc, .python-version
- Панель портов: кто держит порт, PID, проект, кнопка Kill
- Проверка секретов: .env в git, .env без .gitignore, ключи в отслеживаемых файлах
- Размер кэшей по проектам и безопасная чистка (node_modules, .venv, .next, dist, target)
- Группы: запуск/остановка всех проектов папки, сначала бэкенды, порядок через .shelf-group.json
- Фоновые сессии: восстановление после перезапуска, автозапуск при входе
- WSL-проекты: сканирование \\wsl.localhost и запуск через wsl.exe
- Нижние панели: Needs attention, Activity, This machine, Recently changed
- 16 тестов, без телеметрии, всё локально
```

## Пост для Hacker News / Reddit (EN)

Заголовок HN:

```
Show HN: Project Shelf – every local project on one screen, one click to run
```

Текст:

```
I build a lot of small projects with AI and end up with dozens of folders: half of them don't start,
nobody remembers what runs what, and every IDE only knows the workspace you opened.

Project Shelf is a local app that scans the folder where your projects live, detects the stack
(Next, Vite, Astro, Django, FastAPI, Flask, Go, Rust, PHP, .NET, static), and shows the real state:
dependencies installed, .env complete against .env.example, port free and who holds it, git status,
database, runtime version, secrets committed to git, cache sizes.

From there: Run starts the dev server with live logs and finds the URL. Fix creates .env, installs
dependencies, and moves the project off a busy port. Ports shows everything listening and lets you
kill it. Groups start a whole folder (backend first). Sessions survive a restart, startup at login
is a toggle.

Everything is local: 127.0.0.1, no accounts, no telemetry. MIT, Python + FastAPI + plain JS, no
build step.

Windows is the main target (including WSL paths), Linux/macOS work too.

Repo: <link>
```

## Пост для Habr / Telegram (RU)

```
Собрал Project Shelf — локальный дашборд для всех своих проектов на Windows.

Проблема: после вайб-кодинга в папках лежат десятки проектов. Половина не запускается, никто не
помнит, что где, а IDE видит только открытый workspace.

Что делает:
— сканирует папку и находит проекты: Next, Vite, Astro, Django, FastAPI, Flask, Go, Rust, PHP, .NET, статика;
— показывает состояние: зависимости, .env против .env.example, занятость порта и кто его держит,
  git, база, версия Node/Python, секреты в git, размер кэшей;
— Run запускает с логами и сам находит URL;
— Fix создаёт .env, ставит зависимости и уводит с занятого порта;
— Ports показывает все порты с процессами и кнопкой Kill;
— группы запускают всю папку, сначала бэкенды;
— сессии переживают перезапуск, автозапуск при входе — один тумблер;
— WSL-проекты через \\wsl.localhost тоже видит.

Всё локально: 127.0.0.1, без аккаунтов и телеметрии. Бесплатно, MIT.

Стек: Python + FastAPI + ванильный JS, без сборки. 16 тестов.

Ссылка: <link>
```

## Первый коммит

```
git init
git add .
git commit -m "0.2.0: local project dashboard with fix, ports, groups, WSL and secrets checks"
```
