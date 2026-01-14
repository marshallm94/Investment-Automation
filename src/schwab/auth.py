"""Charles Schwab OAuth2 authentication handling."""

import base64
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

import httpx

from src.config import settings

logger = logging.getLogger(__name__)

SCHWAB_AUTH_URL = "https://api.schwabapi.com/v1/oauth/authorize"
SCHWAB_TOKEN_URL = "https://api.schwabapi.com/v1/oauth/token"


class SchwabAuth:
    """Handles OAuth2 authentication with Charles Schwab API."""

    def __init__(self) -> None:
        self.app_key = settings.schwab_app_key
        self.app_secret = settings.schwab_app_secret
        self.callback_url = settings.schwab_callback_url
        self.token_path = Path(settings.schwab_token_path)
        self._token_data: dict | None = None

    def _get_basic_auth_header(self) -> str:
        """Generate Basic auth header for token requests."""
        credentials = f"{self.app_key}:{self.app_secret}"
        encoded = base64.b64encode(credentials.encode()).decode()
        return f"Basic {encoded}"

    def get_authorization_url(self) -> str:
        """Get the URL for user authorization."""
        return (
            f"{SCHWAB_AUTH_URL}?"
            f"client_id={self.app_key}&"
            f"redirect_uri={self.callback_url}&"
            f"response_type=code"
        )

    def exchange_code_for_token(self, authorization_code: str) -> dict:
        """Exchange authorization code for access token."""
        with httpx.Client() as client:
            response = client.post(
                SCHWAB_TOKEN_URL,
                headers={
                    "Authorization": self._get_basic_auth_header(),
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                data={
                    "grant_type": "authorization_code",
                    "code": authorization_code,
                    "redirect_uri": self.callback_url,
                },
            )
            response.raise_for_status()
            token_data = response.json()

        self._save_token(token_data)
        return token_data

    def refresh_token(self) -> dict:
        """Refresh the access token using refresh token."""
        token_data = self._load_token()
        if not token_data or "refresh_token" not in token_data:
            raise ValueError("No refresh token available. Re-authorization required.")

        with httpx.Client() as client:
            response = client.post(
                SCHWAB_TOKEN_URL,
                headers={
                    "Authorization": self._get_basic_auth_header(),
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": token_data["refresh_token"],
                },
            )
            response.raise_for_status()
            new_token_data = response.json()

        self._save_token(new_token_data)
        return new_token_data

    def get_access_token(self) -> str:
        """Get a valid access token, refreshing if necessary."""
        token_data = self._load_token()
        if not token_data:
            raise ValueError("No token available. Authorization required.")

        # Check if token is expired (with 5 minute buffer)
        expires_at = datetime.fromisoformat(token_data.get("expires_at", "1970-01-01"))
        if datetime.utcnow() >= expires_at - timedelta(minutes=5):
            logger.info("Access token expired or expiring soon, refreshing...")
            token_data = self.refresh_token()

        return token_data["access_token"]

    def _save_token(self, token_data: dict) -> None:
        """Save token data to file."""
        # Calculate expiration time
        expires_in = token_data.get("expires_in", 1800)
        expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
        token_data["expires_at"] = expires_at.isoformat()

        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.token_path, "w") as f:
            json.dump(token_data, f)

        self._token_data = token_data
        logger.info("Token saved successfully")

    def _load_token(self) -> dict | None:
        """Load token data from file."""
        if self._token_data:
            return self._token_data

        if not self.token_path.exists():
            return None

        with open(self.token_path) as f:
            self._token_data = json.load(f)

        return self._token_data

    def is_authenticated(self) -> bool:
        """Check if we have valid authentication."""
        try:
            self.get_access_token()
            return True
        except (ValueError, httpx.HTTPError):
            return False
