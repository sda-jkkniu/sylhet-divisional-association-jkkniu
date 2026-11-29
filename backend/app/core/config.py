"""Application settings (Phase 6 D2).

All values come from environment variables / a local `.env` file.
No real secret lives in this file — the defaults below are dummy
placeholders that must be replaced in `.env` for real use.
"""

from functools import lru_cache
from typing import Annotated

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# The dummy JWT placeholder — production must replace it with a
# long random key (Render generates one, see render.yaml).
DUMMY_JWT_SECRET = "change-me-in-production"


class Settings(BaseSettings):
    """Backend configuration loaded from the environment."""

    model_config = SettingsConfigDict(
        # `.env` next to the backend folder first, then the project-root one.
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"
    app_name: str = "Sylhet Divisional Association API"
    api_v1_prefix: str = "/api/v1"

    # Dummy placeholder — real value belongs in `.env`, never in GitHub.
    database_url: str = "postgresql+psycopg://user:password@localhost:5432/sda_db"
    # Dummy placeholder — must be replaced with a long random key in `.env`.
    # Production refuses to start with it (see _validate_production).
    jwt_secret_key: str = DUMMY_JWT_SECRET
    # JWT settings (Phase 8): access token 8 hours, refresh token 7 days.
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    refresh_token_expire_days: int = 7
    # Login lockout (Phase 8 Step 1, Phase 2 decision): 5 failed
    # attempts inside 15 minutes lock the account for 15 minutes.
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    # Password reset tokens (Phase 8 Step 2, Phase 2 decision):
    # 1 hour, single-use, stored hashed.
    reset_token_expire_minutes: int = 60

    next_public_api_url: str = "http://localhost:8000"

    # Comma-separated in `.env`, e.g. http://localhost:3000,https://example.org
    # NoDecode: pydantic-settings would otherwise try to JSON-decode the
    # string before our validator runs, which fails on plain text.
    allowed_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value):
        # pydantic-settings tries to JSON-decode list values from `.env`,
        # so a plain comma-separated string would fail — split it ourselves.
        if isinstance(value, str):
            return [v.strip() for v in value.split(",") if v.strip()]
        return value

    # Media storage (Cloudinary — provider decided in Phase 17 Step 1).
    # Empty means local-disk storage (development + tests).
    cloudinary_cloud_name: str = ""
    cloudinary_api_key: str = ""
    cloudinary_api_secret: str = ""
    # Email (Resend — provider decided in Phase 17 Step 1).
    # Empty means email is skipped gracefully (development + tests).
    resend_api_key: str = ""
    # Resend's test sender works without a verified domain; replace
    # with the association's verified sender once DNS is set up.
    email_from: str = "SDA JKKNIU <onboarding@resend.dev>"
    # Public frontend URL, used for login/reset links inside emails.
    frontend_url: str = "http://localhost:3000"

    @model_validator(mode="after")
    def _validate_production(self):
        if self.environment != "production":
            return self
        if (
            self.jwt_secret_key == DUMMY_JWT_SECRET
            or len(self.jwt_secret_key) < 32
        ):
            raise ValueError(
                "In production JWT_SECRET_KEY must be a long random key "
                "(>= 32 characters), never the dummy placeholder."
            )
        if not any(
            origin.startswith("https://") for origin in self.allowed_origins
        ):
            raise ValueError(
                "In production ALLOWED_ORIGINS must include at least one "
                "https:// origin (the Vercel production domain)."
            )
        return self

    @property
    def cloudinary_configured(self) -> bool:
        """True when all three Cloudinary values are set."""
        return bool(
            self.cloudinary_cloud_name
            and self.cloudinary_api_key
            and self.cloudinary_api_secret
        )

    @property
    def resend_configured(self) -> bool:
        """True when a Resend API key is set."""
        return bool(self.resend_api_key)


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()
