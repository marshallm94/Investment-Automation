# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Investment-Automation is a backend application that automates long-term investment strategies using the Charles Schwab Developer API. The core feature is Dollar Cost Averaging (DCA) with rollover support—if an allocated amount is insufficient to purchase a symbol, it rolls over to the next investment date.

## Tech Stack

- **Language:** Python 3.12
- **Database:** PostgreSQL 16
- **ORM:** SQLModel (SQLAlchemy + Pydantic)
- **Migrations:** Liquibase (YAML changelogs)
- **HTTP Client:** httpx
- **Scheduler:** APScheduler
- **Containerization:** Docker Compose
- **Brokerage API:** Charles Schwab Developer API

## Local Development Setup

### Prerequisites

- Python 3.12+ (via pyenv)
  ```bash
  # Install pyenv (if not already installed)
  # macOS
  brew install pyenv

  # Linux
  curl https://pyenv.run | bash

  # Add to shell (add these to ~/.bashrc or ~/.zshrc)
  export PYENV_ROOT="$HOME/.pyenv"
  export PATH="$PYENV_ROOT/bin:$PATH"
  eval "$(pyenv init -)"

  # Install Python 3.12
  pyenv install 3.12
  pyenv local 3.12  # Sets version for this project

  # Create virtual environment
  python -m venv .venv
  source .venv/bin/activate

  # Install dependencies
  pip install -e ".[dev]"
  ```
- Docker and Docker Compose

### Setup Steps

1. **Clone and enter the repository**
   ```bash
   cd Investment-Automation
   ```

2. **Create environment file**
   ```bash
   cp .env.example .env
   ```

3. **Configure Schwab API credentials**

   Get credentials from https://developer.schwab.com/:
   - Create an app to get your App Key and Secret
   - Set the callback URL (use `https://127.0.0.1` for local dev)

   Edit `.env` and fill in:
   ```
   SCHWAB_APP_KEY=your_app_key
   SCHWAB_APP_SECRET=your_app_secret
   ```

4. **Start services with Docker**
   ```bash
   docker compose up --build
   ```
   This starts PostgreSQL and runs Liquibase migrations automatically.

5. **Authenticate with Schwab** (first time only)
   ```bash
   # Get the authorization URL
   docker compose exec app python -m src.cli auth-url

   # Visit the URL, authorize, then exchange the code
   docker compose exec app python -m src.cli auth-token <code_from_redirect>
   ```

### Running without Docker (optional)

```bash
# Start PostgreSQL separately (or use local install)
docker compose up -d db

# Set DATABASE_URL for local PostgreSQL
export DATABASE_URL=postgresql://investment:investment_secret@localhost:5432/investment_automation

# Run the app
python -m src.main
```

## Schwab OAuth Authentication

### Callback URL

Use `https://127.0.0.1` as the callback URL in both local development and production. This works because:

1. The OAuth flow is only performed once during initial setup (or when refresh tokens expire after ~7 days of inactivity)
2. After authorization, Schwab redirects to the callback URL with a `code` parameter
3. The redirect will fail to load (nothing is listening on 127.0.0.1), but you can copy the `code` from the browser's URL bar
4. The CLI exchanges the code for tokens, which are then refreshed automatically

### Production Authentication Flow

```bash
# SSH into production server
ssh user@your-server

# Get the authorization URL
docker compose exec app python -m src.cli auth-url

# Copy the URL and open it in your local browser
# Authorize the app, then copy the 'code' parameter from the failed redirect URL
# Example: https://127.0.0.1?code=ABC123... → copy 'ABC123...'

# Back on the server, exchange the code for tokens
docker compose exec app python -m src.cli auth-token ABC123...
```

### Token Refresh

Once authenticated, the app automatically refreshes tokens before they expire. Tokens are stored in the path specified by `SCHWAB_TOKEN_PATH` (default: `/app/data/schwab_token.json`). Refresh tokens expire after ~7 days of inactivity, requiring re-authentication.

## Development Commands

```bash
# Start services (database + app)
docker compose up --build

# Run tests
pytest

# Run single test
pytest tests/test_dca_engine.py::TestDCAEngine::test_execute_dca_rollover_when_insufficient_funds

# Lint
ruff check src/

# Type check
mypy src/
```

## Liquibase Commands

```bash
# Run migrations (inside container or with proper JDBC URL)
liquibase --changelog-file=changelog/db.changelog-master.yaml update

# Check migration status
liquibase --changelog-file=changelog/db.changelog-master.yaml status

# Rollback last changeset
liquibase --changelog-file=changelog/db.changelog-master.yaml rollback-count 1

# Generate SQL without applying
liquibase --changelog-file=changelog/db.changelog-master.yaml update-sql
```

Changelogs are in `liquibase/changelog/` using YAML format. Each changeset needs a unique `id` and `author`.

## CLI Commands

```bash
# Get Schwab authorization URL
python -m src.cli auth-url

# Exchange auth code for token
python -m src.cli auth-token <code>

# List linked Schwab accounts
python -m src.cli list-accounts

# Add account to database
python -m src.cli add-account <schwab_id> <name>

# Add DCA configuration
python -m src.cli add-dca <account_id> <symbol> <amount> <frequency> [--day-of-week N] [--day-of-month N]

# List all DCA configs
python -m src.cli list-dca

# Get stock quote
python -m src.cli quote <symbol>
```

## Architecture

```
src/
├── main.py           # Application entry point, starts scheduler
├── cli.py            # CLI for account/DCA management
├── config.py         # Settings from environment variables
├── db/
│   ├── base.py       # SQLModel engine and session
│   └── models.py     # Account, DCAConfig, InvestmentExecution models
├── schwab/
│   ├── auth.py       # OAuth2 authentication with Schwab
│   └── client.py     # API client for quotes and orders
├── dca/
│   └── engine.py     # DCA execution logic with rollover
└── scheduler/
    └── jobs.py       # APScheduler job definitions

liquibase/
├── liquibase.properties
└── changelog/
    ├── db.changelog-master.yaml   # Main changelog (includes others)
    └── 001-initial-schema.yaml    # Initial tables
```

## Key Design Decisions

- **Rollover logic** - When allocated funds are insufficient to buy a symbol, the amount accumulates in `DCAConfig.rollover_balance` until the next investment date
- **Whole shares only** - Schwab API doesn't support fractional shares for all symbols, so we buy whole shares and rollover remainder
- **Market orders** - Uses market orders at 9:30 AM ET (market open) for simplicity
- **Symbol-level granularity** - DCA is configured per symbol with individual frequency (daily/weekly/biweekly/monthly)

## Database Models

- **Account** - Links to a Schwab account by `schwab_account_id`
- **DCAConfig** - Investment configuration: symbol, amount, frequency, rollover balance
- **InvestmentExecution** - Execution history with status (pending/executed/rolled_over/failed)
