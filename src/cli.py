"""CLI tools for managing investment automation."""

import argparse
import sys
from decimal import Decimal

from sqlmodel import Session, select

from src.db.base import engine
from src.db.models import Account, DCAConfig, InvestmentFrequency
from src.schwab.auth import SchwabAuth
from src.schwab.client import SchwabClient


def cmd_auth_url() -> None:
    """Print the Schwab authorization URL."""
    auth = SchwabAuth()
    print("Visit this URL to authorize the application:")
    print(auth.get_authorization_url())
    print("\nAfter authorizing, you'll be redirected to your callback URL.")
    print("Copy the 'code' parameter from the URL and run:")
    print("  python -m src.cli auth-token <code>")


def cmd_auth_token(code: str) -> None:
    """Exchange authorization code for access token."""
    auth = SchwabAuth()
    try:
        token_data = auth.exchange_code_for_token(code)
        print("Successfully authenticated!")
        print(f"Token expires at: {token_data.get('expires_at')}")
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


def cmd_list_accounts() -> None:
    """List Schwab accounts."""
    client = SchwabClient()
    try:
        accounts = client.get_accounts()
        print("Schwab Accounts:")
        for account in accounts:
            acc_info = account.get("securitiesAccount", {})
            print(f"  - {acc_info.get('accountNumber')}: {acc_info.get('type')}")
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)
    finally:
        client.close()


def cmd_add_account(schwab_id: str, name: str) -> None:
    """Add a Schwab account to the database."""
    with Session(engine) as session:
        try:
            account = Account(schwab_account_id=schwab_id, name=name)
            session.add(account)
            session.commit()
            print(f"Account '{name}' ({schwab_id}) added successfully.")
        except Exception as e:
            session.rollback()
            print(f"Error: {e}")
            sys.exit(1)


def cmd_add_dca(
    account_id: int,
    symbol: str,
    amount: str,
    frequency: str,
    day_of_week: int | None,
    day_of_month: int | None,
) -> None:
    """Add a DCA configuration."""
    with Session(engine) as session:
        try:
            freq = InvestmentFrequency(frequency)
            config = DCAConfig(
                account_id=account_id,
                symbol=symbol.upper(),
                amount_per_period=Decimal(amount),
                frequency=freq,
                day_of_week=day_of_week,
                day_of_month=day_of_month,
            )
            session.add(config)
            session.commit()
            print(f"DCA config for {symbol} added: ${amount} {frequency}")
        except Exception as e:
            session.rollback()
            print(f"Error: {e}")
            sys.exit(1)


def cmd_list_dca() -> None:
    """List all DCA configurations."""
    with Session(engine) as session:
        configs = session.exec(select(DCAConfig)).all()
        if not configs:
            print("No DCA configurations found.")
            return

        print("DCA Configurations:")
        for config in configs:
            status = "active" if config.is_active else "inactive"
            print(
                f"  [{config.id}] {config.symbol}: ${config.amount_per_period} "
                f"{config.frequency.value} ({status}) "
                f"[rollover: ${config.rollover_balance}]"
            )


def cmd_quote(symbol: str) -> None:
    """Get a quote for a symbol."""
    client = SchwabClient()
    try:
        quote = client.get_quote(symbol.upper())
        print(f"{quote.symbol}:")
        print(f"  Last: ${quote.last_price}")
        print(f"  Bid:  ${quote.bid_price}")
        print(f"  Ask:  ${quote.ask_price}")
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)
    finally:
        client.close()


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Investment Automation CLI")
    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Auth commands
    subparsers.add_parser("auth-url", help="Get Schwab authorization URL")

    auth_token = subparsers.add_parser("auth-token", help="Exchange auth code for token")
    auth_token.add_argument("code", help="Authorization code from Schwab")

    # Account commands
    subparsers.add_parser("list-accounts", help="List Schwab accounts")

    add_account = subparsers.add_parser("add-account", help="Add account to database")
    add_account.add_argument("schwab_id", help="Schwab account ID")
    add_account.add_argument("name", help="Account name")

    # DCA commands
    add_dca = subparsers.add_parser("add-dca", help="Add DCA configuration")
    add_dca.add_argument("account_id", type=int, help="Account ID")
    add_dca.add_argument("symbol", help="Stock symbol")
    add_dca.add_argument("amount", help="Amount per period")
    add_dca.add_argument(
        "frequency", choices=["daily", "weekly", "biweekly", "monthly"], help="Frequency"
    )
    add_dca.add_argument("--day-of-week", type=int, help="Day of week (0=Mon)")
    add_dca.add_argument("--day-of-month", type=int, help="Day of month (1-28)")

    subparsers.add_parser("list-dca", help="List DCA configurations")

    # Quote command
    quote_cmd = subparsers.add_parser("quote", help="Get stock quote")
    quote_cmd.add_argument("symbol", help="Stock symbol")

    args = parser.parse_args()

    if args.command == "auth-url":
        cmd_auth_url()
    elif args.command == "auth-token":
        cmd_auth_token(args.code)
    elif args.command == "list-accounts":
        cmd_list_accounts()
    elif args.command == "add-account":
        cmd_add_account(args.schwab_id, args.name)
    elif args.command == "add-dca":
        cmd_add_dca(
            args.account_id,
            args.symbol,
            args.amount,
            args.frequency,
            args.day_of_week,
            args.day_of_month,
        )
    elif args.command == "list-dca":
        cmd_list_dca()
    elif args.command == "quote":
        cmd_quote(args.symbol)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
