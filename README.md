# LogTool — JSON Log Analyzer

[![CI - Test and Publish Docker Image](https://github.com/Kharageous/logtool/actions/workflows/tests.yml/badge.svg)](https://github.com/Kharageous/logtool/actions/workflows/tests.yml)

LogTool is a Python command-line application that analyzes JSON Lines (JSONL) log files. It aggregates log entries by severity level and service, identifies malformed or incomplete records, and optionally stores analysis results in PostgreSQL.

The project also demonstrates containerization with Docker, multi-container orchestration with Docker Compose, persistent database storage, and automated Docker image publishing through GitHub Actions.

## Features

- Analyze JSON Lines log files.
- Aggregate log entries by severity level and service.
- Count malformed JSON records and records with missing required fields.
- Display detailed reasons for skipped records.
- Output analysis results as formatted text or JSON.
- Limit displayed results to the top N entries.
- Persist analysis results in PostgreSQL.
- Run the application and database using Docker Compose.
- Automatically test, build, and publish Docker images through GitHub Actions.

## Architecture

```text
                 JSONL Log File
                       |
                       v
                 +-----------+
                 |  LogTool  |
                 |  Python   |
                 +-----------+
                       |
                Analyze records
                       |
             +---------+---------+
             |                   |
             v                   v
       CLI Report            PostgreSQL
       Text / JSON           JSONB Storage
                                 |
                                 v
                         Persistent Volume
```

The application can run directly through Python or inside a Docker container. Docker Compose provides the PostgreSQL service and connects it to the application through an isolated Docker network.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.12 | Application runtime |
| argparse | Command-line argument parsing |
| pytest | Automated testing |
| PostgreSQL 16 | Persistent analysis storage |
| psycopg2-binary | PostgreSQL Python driver |
| Docker | Application containerization |
| Docker Compose | Multi-container orchestration |
| GitHub Actions | CI and Docker image publishing |
| Docker Hub | Container image registry |

## Project Structure

```text
logtool/
├── .github/
│   └── workflows/
│       └── tests.yml
├── .dockerignore
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── logtool.py
├── requirements.txt
├── sample.log
├── sample_broken.log
├── test_logtool.py
└── README.md
```

## Requirements

For local Python execution:

- Python 3.10 or later
- pip

For Docker-based execution:

- Docker Engine or Docker Desktop
- Docker Compose v2

## Installation

Clone the repository:

```bash
git clone git@github.com:Kharageous/logtool.git
cd logtool
```

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

The PostgreSQL driver is required when using database storage. Basic log analysis uses Python's standard library.

## Usage

### Analyze a log file

```bash
python3 logtool.py sample.log
```

Example output:

```text
Levels:   {'INFO': 3, 'ERROR': 3, 'WARN': 1}
Services: {'trainer': 4, 'dataloader': 2, 'checkpoint': 1}
Skipped:  0
```

### Show skipped-record reasons

```bash
python3 logtool.py sample_broken.log --show-reasons
```

### Output JSON

```bash
python3 logtool.py sample.log --json
```

### Display the top N entries

```bash
python3 logtool.py sample.log --top 2
```

The top N limit is applied independently to severity levels and services in the formatted report.

### Command-line options

| Argument | Description |
|---|---|
| `path` | Input JSONL log file |
| `--show-reasons` | Display reasons for skipped records |
| `--json` | Output the complete analysis result as JSON |
| `--top N` | Display only the top N levels and services |
| `--db URL` | Save analysis results to PostgreSQL |

## Input Format

Each line must contain a JSON object with the following required fields:

```json
{
  "level": "ERROR",
  "service": "trainer",
  "message": "Training process failed"
}
```

The analyzer uses `level` and `service` for aggregation.

Malformed JSON lines and records missing required fields are counted as skipped records.

## PostgreSQL Storage

LogTool can persist analysis results in PostgreSQL.

The application creates an `analyses` table if it does not already exist.

The table contains:

| Column | Type | Description |
|---|---|---|
| `id` | SERIAL | Primary key |
| `analyzed_at` | TIMESTAMP | Analysis timestamp |
| `levels` | JSONB | Severity-level counts |
| `services` | JSONB | Service counts |
| `skipped` | INTEGER | Number of skipped records |

To connect to a PostgreSQL instance:

```bash
python3 logtool.py sample.log \
  --db "postgresql://USER:PASSWORD@HOST:5432/DATABASE"
```

Replace the connection values with your PostgreSQL credentials and connection details.

## Docker

Build the image:

```bash
docker build -t logtool:v1 .
```

Run the container:

```bash
docker run --rm logtool:v1
```

The default container command analyzes `sample.log`.

To use a different input file, ensure that the file is available inside the container and override the default command.

## Docker Compose

Docker Compose starts PostgreSQL and runs LogTool against it.

### 1. Configure environment variables

Create a local `.env` file in the project root:

```dotenv
POSTGRES_USER=your_user
POSTGRES_PASSWORD=your_password
POSTGRES_DB=your_database
```

Use your own credentials. Do not commit `.env` to Git.

### 2. Start the services

```bash
docker compose up --build -d
```

Compose builds the LogTool image, starts PostgreSQL, waits for its health check, and then runs the analysis job.

### 3. Check service status

```bash
docker compose ps -a
```

The PostgreSQL container should remain running and healthy. LogTool is a one-shot job, so it exits after completing its analysis.

### 4. View application logs

```bash
docker compose logs logtool
```

### 5. Query stored results

```bash
docker compose exec postgres sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Inside the PostgreSQL prompt:

```sql
SELECT * FROM analyses;
```

Exit PostgreSQL with:

```sql
\q
```

### 6. Stop the services

```bash
docker compose down
```

The named PostgreSQL volume preserves database data when containers are removed.

**Warning:** `docker compose down -v` also removes the named volume and its stored database data.

## Continuous Integration and Docker Image Publishing

The project uses GitHub Actions to automate testing and Docker image publication.

The workflow is defined in:

```text
.github/workflows/tests.yml
```

### CI pipeline

On pushes and pull requests targeting `main`:

1. GitHub checks out the repository.
2. Python 3.12 is configured.
3. Application dependencies and pytest are installed.
4. The automated test suite runs.

### Docker image publishing

On pushes to `main`, after the test job succeeds:

1. Docker Buildx is configured.
2. GitHub Actions authenticates with Docker Hub using repository secrets.
3. The Docker image is built.
4. The image is pushed with two tags.

Published image tags:

```text
kharageous/logtool:latest
kharageous/logtool:sha-<commit-sha>
```

The workflow requires these GitHub repository secrets:

- `DOCKERHUB_USERNAME`
- `DOCKERHUB_TOKEN`

### Pull the published image

```bash
docker pull kharageous/logtool:latest
```

Run it:

```bash
docker run --rm kharageous/logtool:latest
```

Docker Hub repository:

https://hub.docker.com/r/kharageous/logtool

## Running Tests

Run the test suite from the repository root:

```bash
python3 -m pytest -v
```

The tests cover:

- Severity-level and service aggregation
- Analysis of valid, malformed, and mixed JSONL records
- Validation of record types, required keys, and field types
- Missing files, directory paths, and permission errors
- Invalid UTF-8 input handling
- Top-N result limiting
- Analysis result structure
- PostgreSQL connection failures
- Database execution and commit failures
- Transaction rollback and connection cleanup
- CLI database error reporting and exit status

## Configuration and Security

- Database credentials are configured through local environment variables.
- `.env` is excluded from Git using `.gitignore`.
- `.env` is also excluded from the Docker build context using `.dockerignore`.
- Docker Hub credentials are stored in GitHub repository secrets.
- PostgreSQL data is persisted in a named Docker volume.

For production deployment, use managed secrets, restrict database network exposure, and apply appropriate database access controls.

## Current Scope

LogTool is a learning and infrastructure project demonstrating Python automation, automated testing, Docker, PostgreSQL, container networking, persistent storage, and CI/CD.

It is not yet a production-grade distributed log processing platform. Features such as streaming ingestion, authentication, API access, and distributed processing are outside the current implementation.

## Repository

GitHub: https://github.com/Kharageous/logtool

Docker Hub: https://hub.docker.com/r/kharageous/logtool
