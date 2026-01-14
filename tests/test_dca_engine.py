"""Tests for the DCA engine."""

from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from sqlmodel import Session

from src.db.models import DCAConfig, ExecutionStatus
from src.dca.engine import DCAEngine
from src.schwab.client import OrderResult


class TestDCAEngine:
    """Tests for DCAEngine class."""

    def test_execute_dca_rollover_when_insufficient_funds(
        self,
        test_db: Session,
        test_dca_config: DCAConfig,
        mock_schwab_client: MagicMock,
    ):
        """Test that funds roll over when insufficient for purchase."""
        # Setup: amount is $100, price is $150, so can't buy any shares
        mock_schwab_client.calculate_shares_for_amount.return_value = (
            Decimal("0"),
            Decimal("100.00"),
        )

        engine = DCAEngine(mock_schwab_client, test_db)
        execution = engine.execute_dca(test_dca_config)

        assert execution.status == ExecutionStatus.ROLLED_OVER
        assert execution.amount_rolled_over == Decimal("100.00")
        assert test_dca_config.rollover_balance == Decimal("100.00")

    def test_execute_dca_success_with_remainder_rollover(
        self,
        test_db: Session,
        test_dca_config: DCAConfig,
        mock_schwab_client: MagicMock,
    ):
        """Test successful purchase with remainder rolling over."""
        # Setup: can buy 2 shares at $150 = $300, with $50 remaining
        test_dca_config.amount_per_period = Decimal("350.00")
        test_db.add(test_dca_config)
        test_db.commit()

        mock_schwab_client.calculate_shares_for_amount.return_value = (
            Decimal("2"),
            Decimal("50.00"),
        )
        mock_schwab_client.place_market_order.return_value = OrderResult(
            order_id="ORD123",
            status="SUBMITTED",
        )

        engine = DCAEngine(mock_schwab_client, test_db)
        execution = engine.execute_dca(test_dca_config)

        assert execution.status == ExecutionStatus.EXECUTED
        assert execution.shares_purchased == Decimal("2")
        assert execution.amount_rolled_over == Decimal("50.00")
        assert test_dca_config.rollover_balance == Decimal("50.00")

    def test_rollover_accumulates_over_periods(
        self,
        test_db: Session,
        test_dca_config: DCAConfig,
        mock_schwab_client: MagicMock,
    ):
        """Test that rollover accumulates correctly over multiple periods."""
        # First period: $100, can't buy ($150 per share)
        mock_schwab_client.calculate_shares_for_amount.return_value = (
            Decimal("0"),
            Decimal("100.00"),
        )

        engine = DCAEngine(mock_schwab_client, test_db)
        engine.execute_dca(test_dca_config)

        assert test_dca_config.rollover_balance == Decimal("100.00")

        # Second period: $100 + $100 rollover = $200, can buy 1 share
        mock_schwab_client.calculate_shares_for_amount.return_value = (
            Decimal("1"),
            Decimal("50.00"),
        )
        mock_schwab_client.place_market_order.return_value = OrderResult(
            order_id="ORD456",
            status="SUBMITTED",
        )

        execution = engine.execute_dca(test_dca_config)

        assert execution.status == ExecutionStatus.EXECUTED
        assert execution.amount_available == Decimal("200.00")
        assert test_dca_config.rollover_balance == Decimal("50.00")
