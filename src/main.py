"""Main entry point for the investment automation application."""

import logging
import sys

from src.config import settings
from src.scheduler import InvestmentScheduler

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper()),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("/var/log/investment-automation/app.log"),
    ],
)

logger = logging.getLogger(__name__)


def main() -> None:
    """Main application entry point."""
    logger.info("Investment Automation starting...")

    # Verify Schwab authentication is configured
    if not settings.schwab_app_key or not settings.schwab_app_secret:
        logger.warning(
            "Schwab API credentials not configured. "
            "Set SCHWAB_APP_KEY and SCHWAB_APP_SECRET environment variables."
        )

    # Start the scheduler
    scheduler = InvestmentScheduler()
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Shutdown signal received")
        scheduler.stop()
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise


if __name__ == "__main__":
    main()
