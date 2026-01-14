"""Pytest fixtures for investment automation tests."""

from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from sqlmodel import Session, SQLModel, create_engine

from src.db.models import Account, DCAConfig, InvestmentFrequency
from src.schwab.client import Quote, SchwabClient


@pytest.fixture
def test_db():
    """Create an in-memory SQLite database for testing."""
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def test_account(test_db: Session) -> Account:
    """Create a test account."""
    account = Account(schwab_account_id="TEST123", name="Test Account")
    test_db.add(account)
    test_db.commit()
    test_db.refresh(account)
    return account


@pytest.fixture
def test_dca_config(test_db: Session, test_account: Account) -> DCAConfig:
    """Create a test DCA configuration."""
    config = DCAConfig(
        account_id=test_account.id,
        symbol="AAPL",
        amount_per_period=Decimal("100.00"),
        frequency=InvestmentFrequency.WEEKLY,
        day_of_week=0,
    )
    test_db.add(config)
    test_db.commit()
    test_db.refresh(config)
    return config


@pytest.fixture
def mock_schwab_client() -> MagicMock:
    """Create a mock Schwab client."""
    client = MagicMock(spec=SchwabClient)
    client.get_quote.return_value = Quote(
        symbol="AAPL",
        last_price=Decimal("150.00"),
        bid_price=Decimal("149.95"),
        ask_price=Decimal("150.05"),
        volume=1000000,
    )
    client.calculate_shares_for_amount.return_value = (Decimal("0"), Decimal("100.00"))
    return client
