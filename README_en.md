# Python Website Crawler

[![ru](https://img.shields.io/badge/lang-ru-blue.svg)](./README.md)
[![en](https://img.shields.io/badge/lang-en-red.svg)](./README_en.md)
[![Python](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.128.0-009688.svg)](https://fastapi.tiangolo.com/)
[![Playwright](https://img.shields.io/badge/Playwright-1.57.0-2EAD33.svg)](https://playwright.dev/python/)

A Python web crawler that visits pages through Chromium. The app runs in Docker, provides a simple web UI, displays discovered URLs as a tree, streams progress over WebSocket, and can export the crawl result as JSON.

## Table of Contents

1. [Features](#features)
2. [Tech Stack](#tech-stack)
3. [Requirements](#requirements)
4. [Quick Start](#quick-start)
5. [Management Scripts](#management-scripts)
6. [How to Use](#how-to-use)
7. [Crawler Settings](#crawler-settings)
8. [API](#api)
9. [Project Structure](#project-structure)
10. [Development](#development)
11. [Troubleshooting](#troubleshooting)
12. [Disclaimer and Liability](#disclaimer-and-liability)

## Features

- Crawls website pages with Playwright and headless Chromium.
- Processes links in parallel with multiple workers.
- Supports maximum crawl depth and maximum page limits.
- Can restrict crawling to the starting domain.
- Filters links to images, videos, archives, PDFs, stylesheets, scripts, and fonts.
- Normalizes URLs: scheme, domain, slashes, and default ports.
- Web UI for starting, stopping, and monitoring a crawl.
- Link tree with the ability to open discovered pages in a new tab.
- JSON export.
- Docker Compose setup for quick local startup.

## Tech Stack

- Python 3.13
- FastAPI
- Uvicorn
- Jinja2
- Playwright
- Chromium
- Docker and Docker Compose

## Requirements

The recommended setup requires:

- [Docker Desktop](https://docs.docker.com/desktop/) or Docker Engine
- Docker Compose v2
- Git
- Bash-compatible shell

On Windows, run the commands from Git Bash.

## Quick Start

Clone the repository:

```bash
git clone https://github.com/SkalZOne/Web-Crawler-Python.git
cd Web-Crawler-Python
```

Open the management menu:

```bash
bash ./init.sh
```

Select the script you need from the list. For the first run, `build.sh` is usually the best choice. For later runs, use `start.sh`.

Open the web UI:

```text
http://localhost:8000/
```

Stop the project when finished:

```bash
bash ./scripts/stop.sh
```

## Management Scripts

The main entry point is located in the project root.

| Command | Purpose |
| --- | --- |
| `bash ./init.sh` | Shows the available script menu and runs the selected item |
| `bash ./init.sh 1` | Runs a script by its menu number without interactive input |
| `bash ./init.sh 1 2` | Runs multiple scripts by their menu numbers in sequence |

Worker scripts are located in the `scripts/` directory.

| Command | Purpose |
| --- | --- |
| `bash ./init.sh 1` | Rebuilds the Docker image, starts the container, and updates dependencies |
| `bash ./init.sh 2` | Restarts the container and installs dependencies inside it |
| `bash ./init.sh 3` | Stops the containers |

## How to Use

1. Open the script menu with `bash ./init.sh`.
2. Select the start or build script.
3. Open `http://localhost:8000/`.
4. Enter a starting URL, for example `https://example.com`.
5. Configure workers, crawl depth, page limit, and timeout.
6. Click "Начать" to start.
7. Watch the "Дерево ссылок" and "Логи" blocks for progress.
8. Click "Остановить" if you need to stop the crawl.
9. Click "Скачать JSON" to export the result.

## Crawler Settings

| Setting | Description |
| --- | --- |
| `Ссылка` | The starting page for the crawl |
| `Кол-во процессов` | Number of parallel workers |
| `Максимальная глубина` | How far the crawler follows links from the starting page |
| `Кол-во страниц` | Maximum number of unique URLs to visit |
| `Таймаут` | Page load timeout in seconds |
| `Задержка` | Delay between processed pages |
| `Только этот домен` | If enabled, external domains are skipped |
| `Скрытый браузер` | Runs Chromium in headless mode |

Start with small limits, such as depth `2-3` and `50-100` pages. This makes it easier to validate settings and avoid unnecessary load on a website.

## API

The application runs a FastAPI server on port `8000`.

### `GET /`

Returns the crawler HTML interface.

### `WebSocket /ws`

Used by the web UI to start crawling and receive progress updates.

Example start message:

```json
{
  "action": "start",
  "data": {
    "start_url": "https://example.com",
    "max_workers": 6,
    "max_depth": 3,
    "max_pages": 100,
    "timeout": 30,
    "delay": 0,
    "same_domain_only": true,
    "headless": true
  }
}
```

Example stop message:

```json
{
  "action": "stop"
}
```

### `GET /export/json`

Returns the latest crawl result.

Example response:

```json
{
  "start_url": "https://example.com",
  "visited": ["https://example.com/"],
  "tree": {
    "url": "https://example.com",
    "children": []
  },
  "total": 1
}
```

If no crawl has been started or no data is available, the server returns `404`:

```json
{
  "error": "No data"
}
```

## Project Structure

```text
.
├── docker/
│   ├── Dockerfile
│   └── docker-compose.yml
├── scripts/
│   ├── build.sh
│   ├── start.sh
│   └── stop.sh
├── src/
│   ├── app.py
│   ├── requirements.txt
│   └── templates/
│       └── index.html
├── init.sh
├── README.md
└── README_en.md
```

### Key Files

- `src/app.py` - FastAPI application, WebSocket endpoint, Playwright crawler logic, and JSON export.
- `src/templates/index.html` - Web UI for starting a crawl and viewing the link tree.
- `src/requirements.txt` - Python dependencies.
- `docker/Dockerfile` - Docker image with Python, Playwright, and Chromium.
- `docker/docker-compose.yml` - Service definition that exposes port `8000` and mounts `src/` as a volume.
- `init.sh` - Interactive menu for running scripts from `scripts/`.

## Development

The container starts Uvicorn with `--reload`, and the `src/` directory is mounted into the container as a volume. Python code changes usually reload the application automatically.

View container logs:

```bash
cd docker
docker compose logs -f
```

Rebuild the image after changing the Dockerfile or system dependencies:

```bash
bash ./scripts/build.sh
```

Stop containers manually:

```bash
cd docker
docker compose down
```

## Troubleshooting

### Port 8000 is already in use

Stop the process using port `8000`, or change the port mapping in `docker/docker-compose.yml`:

```yaml
ports:
  - 8001:8000
```

The interface will then be available at `http://localhost:8001/`.

### Docker is not found

Check that Docker is installed and running:

```bash
docker --version
docker compose version
```

### The container does not start after dependency changes

Rebuild the image:

```bash
bash ./scripts/build.sh
```

### Crawling takes too long

Reduce `Кол-во страниц`, `Максимальная глубина`, or `Кол-во процессов`. For large sites, increase limits gradually.

### Some pages are missing from the result

The crawler skips external domains when "Только этот домен" is enabled. It also ignores static asset links such as images, stylesheets, JavaScript, videos, archives, PDFs, and fonts.

## Disclaimer and Liability

This project is intended only for lawful, good-faith, and educational use: testing websites you own, auditing resources you are allowed to inspect, studying page structure, and automating tasks when you have permission.

By using this project, you are solely responsible for your actions, selected settings, crawl targets, request volume, processing of collected data, and compliance with applicable laws. Before running the crawler against a third-party resource, check the site's rules, `robots.txt`, terms of service, API restrictions, personal data requirements, copyright rules, trade secret restrictions, and infrastructure load limits.

Do not use this project for unauthorized access, bypassing technical restrictions, collecting data against website rules, violating privacy, attacking infrastructure, overloading services, distributing harmful activity, or any other unlawful purpose.

The project is provided as is, without guarantees of correctness, fitness for a particular purpose, uninterrupted operation, security, or compliance with any specific website rules or jurisdiction. The author and contributors are not responsible for direct or indirect damages, account or IP blocks, third-party claims, data loss, violations of website rules, or legal consequences arising from the use, modification, or distribution of this project.

This section is not legal advice. If you plan to use the crawler commercially, on third-party websites, or with large data volumes, consult a qualified legal professional.
