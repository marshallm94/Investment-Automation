"""Charles Schwab API client for trading operations."""

import logging
from dataclasses import dataclass
from decimal import Decimal

import httpx

from src.schwab.auth import SchwabAuth

logger = logging.getLogger(__name__)

SCHWAB_TRADER_API_BASE = "https://api.schwabapi.com/trader/v1"
SCHWAB_MARKET_DATA_BASE = "https://api.schwabapi.com/marketdata/v1"


@dataclass
class Quote:
    """Stock quote data."""

    symbol: str
    last_price: Decimal
    bid_price: Decimal
    ask_price: Decimal
    volume: int


@dataclass
class OrderResult:
    """Result of an order submission."""

    order_id: str
    status: str
    filled_quantity: Decimal | None = None
    filled_price: Decimal | None = None


@dataclass
class AccountBalance:
    """Account balance information."""

    account_id: str
    cash_available: Decimal
    buying_power: Decimal


class SchwabClient:
    """Client for interacting with Charles Schwab API."""

    def __init__(self, auth: SchwabAuth | None = None) -> None:
        self.auth = auth or SchwabAuth()
        self._client: httpx.Client | None = None

    def _get_client(self) -> httpx.Client:
        """Get or create HTTP client with auth headers."""
        if self._client is None:
            self._client = httpx.Client(
                headers={
                    "Authorization": f"Bearer {self.auth.get_access_token()}",
                    "Accept": "application/json",
                },
                timeout=30.0,
            )
        return self._client

    def _refresh_client(self) -> None:
        """Refresh the client with new auth token."""
        if self._client:
            self._client.close()
        self._client = None

    def get_accounts(self) -> list[dict]:
        """Get all linked trading accounts."""
        client = self._get_client()
        response = client.get(f"{SCHWAB_TRADER_API_BASE}/accounts")
        response.raise_for_status()
        return response.json()

    def get_account_balance(self, account_id: str) -> AccountBalance:
        """Get account balance and buying power."""
        client = self._get_client()
        response = client.get(
            f"{SCHWAB_TRADER_API_BASE}/accounts/{account_id}",
            params={"fields": "positions"},
        )
        response.raise_for_status()
        data = response.json()

        # Extract balance info from response
        balances = data.get("securitiesAccount", {}).get("currentBalances", {})
        return AccountBalance(
            account_id=account_id,
            cash_available=Decimal(str(balances.get("cashAvailableForTrading", 0))),
            buying_power=Decimal(str(balances.get("buyingPower", 0))),
        )

    def get_quote(self, symbol: str) -> Quote:
        """Get current quote for a symbol."""
        client = self._get_client()
        response = client.get(
            f"{SCHWAB_MARKET_DATA_BASE}/quotes",
            params={"symbols": symbol},
        )
        response.raise_for_status()
        data = response.json()

        quote_data = data.get(symbol, {}).get("quote", {})
        return Quote(
            symbol=symbol,
            last_price=Decimal(str(quote_data.get("lastPrice", 0))),
            bid_price=Decimal(str(quote_data.get("bidPrice", 0))),
            ask_price=Decimal(str(quote_data.get("askPrice", 0))),
            volume=int(quote_data.get("totalVolume", 0)),
        )

    def place_market_order(
        self,
        account_id: str,
        symbol: str,
        quantity: Decimal,
        instruction: str = "BUY",
    ) -> OrderResult:
        """Place a market order for a symbol."""
        client = self._get_client()

        order_payload = {
            "orderType": "MARKET",
            "session": "NORMAL",
            "duration": "DAY",
            "orderStrategyType": "SINGLE",
            "orderLegCollection": [
                {
                    "instruction": instruction,
                    "quantity": float(quantity),
                    "instrument": {
                        "symbol": symbol,
                        "assetType": "EQUITY",
                    },
                }
            ],
        }

        response = client.post(
            f"{SCHWAB_TRADER_API_BASE}/accounts/{account_id}/orders",
            json=order_payload,
        )
        response.raise_for_status()

        # Get order ID from Location header
        location = response.headers.get("Location", "")
        order_id = location.split("/")[-1] if location else "unknown"

        logger.info(f"Market order placed: {instruction} {quantity} {symbol}, order_id={order_id}")

        return OrderResult(
            order_id=order_id,
            status="SUBMITTED",
        )

    def get_order(self, account_id: str, order_id: str) -> dict:
        """Get order details."""
        client = self._get_client()
        response = client.get(
            f"{SCHWAB_TRADER_API_BASE}/accounts/{account_id}/orders/{order_id}",
        )
        response.raise_for_status()
        return response.json()

    def calculate_shares_for_amount(self, symbol: str, amount: Decimal) -> tuple[Decimal, Decimal]:
        """
        Calculate how many whole shares can be purchased for a given amount.

        Returns:
            Tuple of (shares, remaining_amount)
        """
        quote = self.get_quote(symbol)
        price = quote.ask_price if quote.ask_price > 0 else quote.last_price

        if price <= 0:
            raise ValueError(f"Invalid price for {symbol}: {price}")

        # Calculate whole shares only (Schwab doesn't support fractional shares for all symbols)
        shares = int(amount / price)
        cost = Decimal(shares) * price
        remaining = amount - cost

        return Decimal(shares), remaining

    def close(self) -> None:
        """Close the HTTP client."""
        if self._client:
            self._client.close()
            self._client = None
