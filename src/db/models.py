"""SQLModel models for investment automation."""

from datetime import datetime
from decimal import Decimal
from enum import Enum

from sqlmodel import Field, Relationship, SQLModel


class InvestmentFrequency(str, Enum):
    """Frequency options for DCA investments."""

    DAILY = "daily"
    WEEKLY = "weekly"
    BIWEEKLY = "biweekly"
    MONTHLY = "monthly"


class ExecutionStatus(str, Enum):
    """Status of an investment execution."""

    PENDING = "pending"
    EXECUTED = "executed"
    ROLLED_OVER = "rolled_over"
    FAILED = "failed"


class Account(SQLModel, table=True):
    """Schwab account configuration."""

    __tablename__ = "accounts"

    id: int | None = Field(default=None, primary_key=True)
    schwab_account_id: str = Field(max_length=50, unique=True)
    name: str = Field(max_length=100)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    # Relationships
    dca_configs: list["DCAConfig"] = Relationship(back_populates="account")


class DCAConfig(SQLModel, table=True):
    """Dollar Cost Averaging configuration for a symbol."""

    __tablename__ = "dca_configs"

    id: int | None = Field(default=None, primary_key=True)
    account_id: int = Field(foreign_key="accounts.id")
    symbol: str = Field(max_length=10, index=True)
    amount_per_period: Decimal = Field(max_digits=12, decimal_places=2)
    frequency: InvestmentFrequency
    day_of_week: int | None = Field(default=None)  # 0=Monday, 6=Sunday
    day_of_month: int | None = Field(default=None)  # 1-28
    is_active: bool = Field(default=True)
    rollover_balance: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    # Relationships
    account: Account = Relationship(back_populates="dca_configs")
    executions: list["InvestmentExecution"] = Relationship(back_populates="dca_config")


class InvestmentExecution(SQLModel, table=True):
    """Record of an investment execution attempt."""

    __tablename__ = "investment_executions"

    id: int | None = Field(default=None, primary_key=True)
    dca_config_id: int = Field(foreign_key="dca_configs.id")
    scheduled_date: datetime
    executed_at: datetime | None = Field(default=None)
    status: ExecutionStatus = Field(default=ExecutionStatus.PENDING)
    amount_available: Decimal = Field(max_digits=12, decimal_places=2)
    amount_invested: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)
    shares_purchased: Decimal | None = Field(default=None, max_digits=12, decimal_places=6)
    price_per_share: Decimal | None = Field(default=None, max_digits=12, decimal_places=4)
    amount_rolled_over: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    order_id: str | None = Field(default=None, max_length=50)
    error_message: str | None = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.utcnow)

    # Relationships
    dca_config: DCAConfig = Relationship(back_populates="executions")
