"""Enable Banking API client (strictly READ-ONLY DSP2 integration with RS256 JWT)."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import jwt

from app.config import settings


class EnableBankingError(Exception):
    """Base error for Enable Banking API failures."""

    def __init__(self, message: str, status_code: int = 502, code: str = "ENABLE_BANKING_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class EnableBankingConfigError(EnableBankingError):
    """Raised when ENABLE_BANKING_APP_ID or private.pem is missing or invalid."""

    def __init__(self, message: str):
        super().__init__(message, status_code=400, code="CONFIGURATION_MISSING")


class EnableBankingSessionExpiredError(EnableBankingError):
    """Raised when the 90-day DSP2 bank consent or session has expired."""

    def __init__(self, message: str = "Le consentement DSP2 a expiré. Veuillez renouveler votre connexion Caisse d'Épargne."):
        super().__init__(message, status_code=401, code="SESSION_EXPIRED")


class EnableBankingRateLimitError(EnableBankingError):
    """Raised when the bank or Enable Banking enforces DSP2 rate limiting."""

    def __init__(self, message: str = "Limite de requêtes DSP2 atteinte auprès de la banque. Réessayez plus tard."):
        super().__init__(message, status_code=429, code="RATE_LIMITED")


class EnableBankingUnavailableError(EnableBankingError):
    """Raised when Enable Banking or Caisse d'Épargne is temporarily unavailable."""

    def __init__(self, message: str = "La banque ou le service Enable Banking est temporairement indisponible. Réessayez dans quelques minutes."):
        super().__init__(message, status_code=503, code="BANK_UNAVAILABLE")


class EnableBankingClient:
    """
    Strictly read-only client for Enable Banking API.
    Implemented endpoints ONLY:
      - POST /auth
      - POST /sessions
      - GET  /accounts/{uid}/balances
      - GET  /accounts/{uid}/details
      - GET  /accounts/{uid}/transactions
    No payment initiation endpoint is ever exposed or called.
    """

    ASPSP_NAME = "Caisse d'Epargne"  # Exact Enable Banking spelling (no accent on E)
    ASPSP_COUNTRY = "FR"

    def __init__(
        self,
        app_id: str | None = None,
        private_key_path: Path | str | None = None,
        redirect_url: str | None = None,
        api_base: str | None = None,
    ):
        self.app_id = app_id if app_id is not None else settings.enable_banking_app_id
        self.private_key_path = (
            Path(private_key_path) if private_key_path is not None else settings.resolved_private_key_path()
        )
        self.redirect_url = redirect_url if redirect_url is not None else settings.redirect_url
        self.api_base = (api_base or settings.enable_banking_api_base).rstrip("/")

    def is_configured(self) -> bool:
        """Return True if app_id is set and private.pem file exists."""
        return bool(
            self.app_id
            and self.app_id != "votre-app-id-enable-banking"
            and self.private_key_path.is_file()
        )

    def _load_private_key(self) -> str:
        if not self.app_id or self.app_id == "votre-app-id-enable-banking":
            raise EnableBankingConfigError(
                "ENABLE_BANKING_APP_ID n'est pas configuré dans le fichier .env."
            )
        if not self.private_key_path.is_file():
            raise EnableBankingConfigError(
                f"Clé privée RSA introuvable à l'emplacement : {self.private_key_path}"
            )
        try:
            return self.private_key_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise EnableBankingConfigError(
                f"Impossible de lire la clé privée RSA ({self.private_key_path}) : {exc}"
            ) from exc

    def generate_jwt(self, now_ts: int | None = None) -> str:
        """
        Generate an on-the-fly RS256 JWT for Enable Banking API authentication.
        Header:  {"alg": "RS256", "kid": ENABLE_BANKING_APP_ID}
        Payload: {"iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": now, "exp": now + 3600}
        """
        private_key_pem = self._load_private_key()
        now = int(now_ts if now_ts is not None else time.time())
        headers = {
            "alg": "RS256",
            "kid": self.app_id,
        }
        payload = {
            "iss": "enablebanking.com",
            "aud": "api.enablebanking.com",
            "iat": now,
            "exp": now + 3600,
        }
        try:
            token = jwt.encode(payload, private_key_pem, algorithm="RS256", headers=headers)
        except Exception as exc:
            raise EnableBankingConfigError(
                f"Échec de la signature JWT RS256 (vérifiez le format PEM de private.pem) : {exc}"
            ) from exc
        return token if isinstance(token, str) else token.decode("utf-8")

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        token = self.generate_jwt()
        url = f"{self.api_base}{path}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
        if json_body is not None:
            headers["Content-Type"] = "application/json"

        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(30.0)) as client:
                response = await client.request(
                    method,
                    url,
                    headers=headers,
                    json=json_body,
                    params=params,
                )
        except httpx.TimeoutException as exc:
            raise EnableBankingUnavailableError(
                "Délai d'attente dépassé lors de la communication avec Enable Banking / Caisse d'Épargne."
            ) from exc
        except httpx.RequestError as exc:
            raise EnableBankingUnavailableError(
                f"Impossible de joindre l'API Enable Banking : {exc}"
            ) from exc

        if response.status_code < 400:
            return response.json() if response.content else {}

        self._handle_error_response(response)
        return {}

    def _handle_error_response(self, response: httpx.Response) -> None:
        raw_text = response.text[:1000]
        detail = ""
        error_code = ""
        try:
            data = response.json()
            if isinstance(data, dict):
                raw_detail = (
                    data.get("message")
                    or data.get("detail")
                    or data.get("error_description")
                    or data.get("error")
                    or ""
                )
                detail = raw_detail if isinstance(raw_detail, str) else str(raw_detail)
                error_code = str(data.get("error") or data.get("code") or "").upper()
            else:
                detail = str(data)
        except Exception:
            detail = raw_text[:300]

        import logging
        logging.getLogger(__name__).error(
            "Enable Banking API error HTTP %d on %s: %s",
            response.status_code,
            response.request.url if response.request else "unknown",
            raw_text,
        )

        status = response.status_code
        if status == 429 or "RATE_LIMIT" in error_code or "TOO_MANY" in error_code:
            raise EnableBankingRateLimitError(
                detail or "Limite de requêtes DSP2 atteinte auprès de la banque."
            )
        if status in (401, 403) or any(
            k in error_code for k in ("EXPIRED", "INVALID_SESSION", "UNAUTHORIZED", "CONSENT")
        ):
            raise EnableBankingSessionExpiredError(
                detail or "Session DSP2 expirée ou non autorisée. Veuillez renouveler la connexion."
            )
        if status >= 500:
            raise EnableBankingUnavailableError(
                detail or f"Service bancaire temporairement indisponible (HTTP {status})."
            )
        raise EnableBankingError(
            message=detail or f"Erreur API Enable Banking (HTTP {status}) : {raw_text[:200]}",
            status_code=status,
            code=error_code or "ENABLE_BANKING_ERROR",
        )

    async def get_aspsps(self, country: str = "FR") -> list[dict[str, Any]]:
        """Fetch available read-only ASPSPs (banks) for a given country code."""
        params = {"country": country.upper()} if country else None
        data = await self._request("GET", "/aspsps", params=params)
        return data.get("aspsps") or []

    async def start_auth(
        self,
        state: str,
        *,
        aspsp_name: str | None = None,
        aspsp_country: str | None = None,
        valid_days: int = 89,
    ) -> dict[str, Any]:
        """Initiate read-only DSP2 consent (defaults to Caisse d'Epargne FR, valid 89 days)."""
        valid_until = (datetime.now(timezone.utc) + timedelta(days=valid_days)).strftime(
            "%Y-%m-%dT%H:%M:%S+00:00"
        )
        payload = {
            "access": {
                "valid_until": valid_until,
            },
            "aspsp": {
                "name": (aspsp_name or self.ASPSP_NAME).strip(),
                "country": (aspsp_country or self.ASPSP_COUNTRY).strip().upper(),
            },
            "state": state,
            "redirect_url": self.redirect_url,
            "psu_type": "personal",
        }
        return await self._request("POST", "/auth", json_body=payload)

    async def create_session(self, code: str) -> dict[str, Any]:
        """Exchange the OAuth authorization code for an Enable Banking session."""
        return await self._request("POST", "/sessions", json_body={"code": code})

    async def get_account_details(self, account_uid: str) -> dict[str, Any]:
        """Fetch read-only metadata for a specific authorized account."""
        return await self._request("GET", f"/accounts/{account_uid}/details")

    async def get_account_balances(self, account_uid: str) -> dict[str, Any]:
        """Fetch read-only balances for a specific authorized account."""
        return await self._request("GET", f"/accounts/{account_uid}/balances")

    async def get_account_transactions(
        self,
        account_uid: str,
        *,
        date_from: str | None = None,
        continuation_key: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a page of read-only transactions with optional date_from and continuation_key."""
        params: dict[str, Any] = {}
        if date_from:
            params["date_from"] = date_from
        if continuation_key:
            params["continuation_key"] = continuation_key
        return await self._request("GET", f"/accounts/{account_uid}/transactions", params=params)
