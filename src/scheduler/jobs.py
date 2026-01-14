"""Investment scheduler using APScheduler."""

import logging
from datetime import datetime

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlmodel import Session, select

from src.db.base import engine
from src.db.models import DCAConfig
from src.dca.engine import DCAEngine
from src.schwab.client import SchwabClient

logger = logging.getLogger(__name__)


class InvestmentScheduler:
    """
    Scheduler for automated DCA investments.

    Runs a daily job that checks all DCA configurations and
    executes those that are scheduled for today.
    """

    def __init__(self) -> None:
        self.scheduler = BlockingScheduler()
        self._setup_jobs()

    def _setup_jobs(self) -> None:
        """Configure scheduled jobs."""
        # Main investment job - runs at market open (9:30 AM ET)
        # Using 14:30 UTC which is 9:30 AM ET (during EST)
        self.scheduler.add_job(
            self._run_daily_investments,
            CronTrigger(hour=14, minute=30, timezone="UTC"),
            id="daily_investments",
            name="Daily DCA Investment Check",
            replace_existing=True,
        )

        # Health check job - runs every hour
        self.scheduler.add_job(
            self._health_check,
            CronTrigger(minute=0, timezone="UTC"),
            id="health_check",
            name="Hourly Health Check",
            replace_existing=True,
        )

        logger.info("Scheduled jobs configured")

    def _run_daily_investments(self) -> None:
        """Execute all DCA investments scheduled for today."""
        logger.info(f"Starting daily investment run at {datetime.utcnow()}")

        with Session(engine) as session:
            try:
                schwab_client = SchwabClient()
                dca_engine = DCAEngine(schwab_client, session)

                # Get all active configs
                statement = select(DCAConfig).where(DCAConfig.is_active == True)  # noqa: E712
                configs = session.exec(statement).all()

                executed_count = 0
                skipped_count = 0

                for config in configs:
                    if dca_engine.should_execute_today(config):
                        logger.info(f"Executing DCA for {config.symbol}")
                        try:
                            execution = dca_engine.execute_dca(config)
                            logger.info(
                                f"DCA execution for {config.symbol}: {execution.status.value}"
                            )
                            executed_count += 1
                        except Exception as e:
                            logger.error(f"Failed to execute DCA for {config.symbol}: {e}")
                    else:
                        skipped_count += 1

                logger.info(
                    f"Daily investment run complete: {executed_count} executed, "
                    f"{skipped_count} skipped"
                )

            except Exception as e:
                logger.error(f"Error in daily investment run: {e}")

    def _health_check(self) -> None:
        """Periodic health check to verify system is operational."""
        logger.debug(f"Health check at {datetime.utcnow()}")
        # Could add database connectivity check, API check, etc.

    def start(self) -> None:
        """Start the scheduler."""
        logger.info("Starting investment scheduler...")
        self.scheduler.start()

    def stop(self) -> None:
        """Stop the scheduler."""
        logger.info("Stopping investment scheduler...")
        self.scheduler.shutdown()


def run_manual_investment(config_id: int):
    """Manually trigger a DCA investment for testing/one-off execution."""
    with Session(engine) as session:
        config = session.exec(
            select(DCAConfig).where(DCAConfig.id == config_id)
        ).first()
        if not config:
            raise ValueError(f"DCA config {config_id} not found")

        schwab_client = SchwabClient()
        dca_engine = DCAEngine(schwab_client, session)
        execution = dca_engine.execute_dca(config)

        logger.info(f"Manual execution complete: {execution.status.value}")
        return execution
