"""Dollar Cost Averaging execution engine with rollover support."""

import logging
import datetime
from decimal import Decimal

from sqlmodel import Session, select

from src.db.models import (
    DCAConfig,
    ExecutionStatus,
    InvestmentExecution,
    InvestmentFrequency,
)
from src.schwab.client import SchwabClient

logger = logging.getLogger(__name__)


class DCAEngine:
    """
    Engine for executing Dollar Cost Averaging investments.

    Handles the core logic of:
    - Calculating available funds (allocation + rollover)
    - Determining if enough funds exist to buy shares
    - Executing trades via Schwab API
    - Managing rollover when funds are insufficient
    """

    def __init__(self, schwab_client: SchwabClient, session: Session) -> None:
        self.schwab = schwab_client
        self.session = session

    def execute_dca(self, config: DCAConfig) -> InvestmentExecution:
        """
        Execute a single DCA investment for the given configuration.

        This is the main entry point for executing a DCA investment. It:
        1. Calculates total available funds (period amount + rollover)
        2. Gets current price and determines purchasable shares
        3. Either executes the trade or rolls over the full amount
        4. Records the execution result

        Args:
            config: The DCA configuration to execute

        Returns:
            InvestmentExecution record with the result
        """
        now = datetime.datetime.now(datetime.UTC)

        # Calculate total available for this investment
        amount_available = config.amount_per_period + config.rollover_balance

        # Create execution record
        execution = InvestmentExecution(
            dca_config_id=config.id,
            scheduled_date=now,
            amount_available=amount_available,
            status=ExecutionStatus.PENDING,
        )
        self.session.add(execution)

        try:
            # Calculate how many shares we can buy
            shares, remaining = self.schwab.calculate_shares_for_amount(
                config.symbol, amount_available
            )

            if shares <= 0:
                # Not enough to buy even one share - full rollover
                self._handle_rollover(config, execution, amount_available)
            else:
                # Execute the trade
                self._execute_trade(config, execution, shares, remaining)

        except Exception as e:
            logger.error(f"Error executing DCA for {config.symbol}: {e}")
            execution.status = ExecutionStatus.FAILED
            execution.error_message = str(e)
            # On failure, rollover the full amount so user doesn't lose their allocation
            config.rollover_balance = amount_available

        self.session.commit()
        return execution

    def _execute_trade(
        self,
        config: DCAConfig,
        execution: InvestmentExecution,
        shares: Decimal,
        remaining: Decimal,
    ) -> None:
        """Execute the actual trade and update records."""
        # Get account ID from the config's account
        account_id = config.account.schwab_account_id

        # Place the order
        order_result = self.schwab.place_market_order(
            account_id=account_id,
            symbol=config.symbol,
            quantity=shares,
            instruction="BUY",
        )

        # Get the quote again to record the price
        quote = self.schwab.get_quote(config.symbol)
        price = quote.ask_price if quote.ask_price > 0 else quote.last_price

        # Update execution record
        execution.executed_at = datetime.datetime.now(datetime.UTC)
        execution.status = ExecutionStatus.EXECUTED
        execution.shares_purchased = shares
        execution.price_per_share = price
        execution.amount_invested = shares * price
        execution.amount_rolled_over = remaining
        execution.order_id = order_result.order_id

        # Update rollover balance on config (remaining amount rolls to next period)
        config.rollover_balance = remaining

        logger.info(
            f"Executed DCA: {shares} shares of {config.symbol} at ${price}, "
            f"remaining ${remaining} rolled over"
        )

    def _handle_rollover(
        self,
        config: DCAConfig,
        execution: InvestmentExecution,
        amount: Decimal,
    ) -> None:
        """Handle case where funds are insufficient for even one share."""
        execution.status = ExecutionStatus.ROLLED_OVER
        execution.amount_rolled_over = amount
        execution.executed_at = datetime.datetime.now(datetime.UTC)

        # Add full amount to rollover
        config.rollover_balance = amount

        logger.info(
            f"Rolled over ${amount} for {config.symbol} - "
            f"insufficient for purchase at current price"
        )

    def get_pending_executions(self) -> list[DCAConfig]:
        """Get all active DCA configs that should execute now."""
        statement = select(DCAConfig).where(DCAConfig.is_active == True)  # noqa: E712
        return list(self.session.exec(statement).all())

    def should_execute_today(self, config: DCAConfig) -> bool:
        """
        Determine if a DCA config should execute today based on its schedule.

        Args:
            config: The DCA configuration to check

        Returns:
            True if the config should execute today
        """
        now = datetime.datetime.now(datetime.UTC)

        if config.frequency == InvestmentFrequency.DAILY:
            return True

        elif config.frequency == InvestmentFrequency.WEEKLY:
            # Execute on specified day of week (0=Monday)
            return now.weekday() == (config.day_of_week or 0)

        elif config.frequency == InvestmentFrequency.BIWEEKLY:
            # Execute every other week on specified day
            if now.weekday() != (config.day_of_week or 0):
                return False
            # Check if this is an "on" week (based on ISO week number)
            return now.isocalendar()[1] % 2 == 0

        elif config.frequency == InvestmentFrequency.MONTHLY:
            # Execute on specified day of month
            target_day = config.day_of_month or 1
            # Handle end of month (if target is 31 but month has 30 days)
            last_day_of_month = (
                (
                    now.replace(month=now.month % 12 + 1, day=1)
                    - datetime.timedelta(days=1)
                ).day
                if now.month < 12
                else 31
            )
            actual_target = min(target_day, last_day_of_month)
            return now.day == actual_target

        return False
