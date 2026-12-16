import re
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_DATABASE_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # "local" allows the defaults below. Anything else must configure them.
    environment: str = "local"

    # Local Supabase defaults, so tests and `uvicorn --reload` work with no setup.
    database_url: str = LOCAL_DATABASE_URL
    supabase_url: str = "http://127.0.0.1:54321"
    jwt_audience: str = "authenticated"

    cors_allowed_origins: list[str] = []

    # Shared secret for /internal/* routes. Empty disables them.
    internal_secret: SecretStr = SecretStr("")

    db_pool_min_size: int = 1
    db_pool_max_size: int = 5
    jobs_per_tick: int = 25

    # Demo mode (pilots and testers): simulate payment and auto-assign the best
    # available rider. Off everywhere by default. See spec/features/demo-mode.
    demo_mode: bool = False
    # With demo mode on, send every pickup to this rider's number (DEMO-8).
    demo_rider_phone: str | None = None

    # Providers. "fake" keeps everything in memory, for tests and local work.
    payment_provider: Literal["fake", "paystack"] = "fake"
    paystack_secret_key: SecretStr = SecretStr("")
    sms_gateway: Literal["fake", "mnotify"] = "fake"
    mnotify_api_key: SecretStr = SecretStr("")
    sms_sender_id: str = "Imfucuza"
    # Placeholder payer emails for providers that require one: <user id>@<domain>.
    payer_email_domain: str = "payers.imfucuza.app"

    # USSD. The one provider whose callbacks are accepted ("" disables USSD),
    # the secret path segment it calls, and the code shown in SMS.
    ussd_provider: str = ""
    ussd_webhook_token: SecretStr = SecretStr("")
    ussd_code: str = ""
    # Optional addresses the provider calls from (CIDRs). Empty accepts any.
    ussd_allowed_ips: list[str] = []
    # Behind a proxy (Render), the caller is the last X-Forwarded-For entry.
    trust_forwarded_for: bool = False

    # Pickup photos: "supabase" keeps them in a private Storage bucket, read and
    # written with the project's secret key (sb_secret_...).
    photo_store: Literal["fake", "supabase"] = "fake"
    supabase_secret_key: SecretStr = SecretStr("")
    # The waste classifier. "none" sends every plastic pickup to a supervisor.
    classifier: Literal["fake", "http", "none"] = "fake"
    classifier_url: str = ""
    classifier_token: SecretStr = SecretStr("")
    # Plastic. Points per kg by declared type and what the platform pays the
    # rider per verified kg. The rider enters the weight and both sides gain
    # from inflating it, so loads above `plastic_review_above_g` wait for a
    # supervisor, and each household gets one open request and a daily cap.
    points_per_kg: dict[str, int] = {"pet": 10, "hdpe": 10, "pp": 10, "mixed_plastic": 5}
    rider_pay_pesewas_per_kg: int = Field(100, ge=0)
    plastic_max_weight_g: int = Field(25_000, gt=0)
    plastic_review_above_g: int = Field(10_000, gt=0)
    # Lower when the household took the photo for a feature-phone rider.
    plastic_household_review_above_g: int = Field(5_000, gt=0)
    plastic_pickups_per_day: int = Field(5, gt=0)
    # Share of auto-accepted plastic sent to the review queue as an audit sample,
    # so false accepts can be measured (MON-2, signal S3).
    audit_sample_rate: float = Field(0.10, ge=0, le=1)
    # Where MON-3 alerts go: a supervisor's phone in E.164. Empty switches the
    # daily alert off. Ticks-stopped is watched by an external monitor, not here.
    supervisor_alert_phone: str = ""
    # A slow-day alert needs at least this many completions, so one late pickup
    # does not page a supervisor (MON-3).
    completion_alert_min_pickups: int = Field(3, gt=0)
    # MON-4 flags (threat model T8). A household and rider completing this many
    # pickups together in the window is flagged, as are completions faster than
    # the fast-completion threshold.
    collusion_min_pairings: int = Field(5, gt=0)
    fast_completion_minutes: int = Field(15, gt=0)
    # How long a rider has to decide on plastic the classifier was unsure about.
    rider_review_s: int = Field(10 * 60, gt=0)
    # Complaints. How long after a pickup a household can complain, when an
    # undecided dispute is raised again, and how much one supervisor can refund
    # or grant back in a day before a second must approve (threat model T15).
    complaint_window_days: int = Field(7, gt=0)
    dispute_escalate_s: int = Field(48 * 60 * 60, gt=0)
    complaint_refund_daily_pesewas: int = Field(5000, ge=0)
    complaint_points_daily: int = Field(500, ge=0)
    # Rewards. How long a voucher can be used for, and the version of the notice
    # households accept before their name appears on the leaderboard.
    voucher_valid_days: int = Field(30, gt=0)
    leaderboard_consent_version: str = "2026-10-lb1"
    # Decision policy (spec/policy.md, photo checks). Starting values until pilot
    # data calibrates them. Change the version whenever a threshold changes.
    verification_policy_version: str = "2026-10-p1"
    verify_accept_at: float = Field(0.90, gt=0, le=1)
    verify_reject_at: float = Field(0.80, gt=0, le=1)

    # Version of the consent notice households and riders must accept (Act 843).
    consent_version: str = "2026-10-v1"
    # Supabase Auth "Send SMS" hook secret, "v1,whsec_...". Empty disables the hook.
    supabase_sms_hook_secret: SecretStr = SecretStr("")

    # Secret mixed into stored PIN hashes, so a database leak can't be brute-forced.
    pin_pepper: SecretStr = SecretStr("local-pin-pepper")

    # Pricing, in pesewas and percent. Starting values (spec/policy.md).
    refuse_fee_pesewas: int = 1000
    rider_share_percent: int = 70

    # Timings (spec/policy.md, paid pickups). Starting values.
    payment_window_s: int = 15 * 60
    dispatch_window_s: int = 45 * 60
    dispatch_retry_s: int = 3 * 60
    offer_ttl_pwa_s: int = 90
    offer_ttl_ussd_s: int = 5 * 60
    dispatch_radius_m: int = 5000
    gps_fresh_s: int = 10 * 60
    self_report_fresh_s: int = 60 * 60
    arrival_radius_m: int = 150
    # Average tricycle speed for the rough straight-line ETA on the tracking map.
    tracking_rider_speed_kmh: float = Field(18.0, gt=0)
    pin_ttl_s: int = 24 * 60 * 60
    pin_max_attempts: int = 5

    # Rider earnings stay unpaid this long after release, so a dispute can still
    # reach them. Payouts to one rider above the limit in a day need a second supervisor.
    payout_hold_s: int = 48 * 60 * 60
    payout_second_approval_pesewas: int = 20000

    @field_validator("cors_allowed_origins")
    @classmethod
    def _exact_origins(cls, origins: list[str]) -> list[str]:
        # Browsers send the origin without a trailing slash and match it exactly.
        origins = [origin.rstrip("/").lower() for origin in origins]
        for origin in origins:
            if not re.fullmatch(r"https?://[^/\s*?#]+", origin):
                raise ValueError(f"{origin!r} is not an origin like https://imfucuza.vercel.app")
        return origins

    @field_validator("points_per_kg")
    @classmethod
    def _every_type_priced(cls, rates: dict[str, int]) -> dict[str, int]:
        types = {"pet", "hdpe", "pp", "mixed_plastic"}
        if set(rates) != types or any(rate < 0 for rate in rates.values()):
            raise ValueError(f"give a points rate of 0 or more for each of {sorted(types)}")
        return rates

    def check_deployable(self) -> None:
        """Refuse to start a deployed Engine that would silently do nothing:
        without the internal secret no timers run, so holds are never refunded."""
        if self.environment == "local":
            return
        missing = []
        if self.database_url == LOCAL_DATABASE_URL:
            missing.append("DATABASE_URL")
        if not self.internal_secret.get_secret_value():
            missing.append("INTERNAL_SECRET")
        if "127.0.0.1" in self.supabase_url or "localhost" in self.supabase_url:
            missing.append("SUPABASE_URL")
        if self.pin_pepper.get_secret_value() == "local-pin-pepper":
            missing.append("PIN_PEPPER")
        # Fakes keep money and messages in memory: never outside local work.
        if self.payment_provider != "paystack":
            missing.append("PAYMENT_PROVIDER=paystack")
        if not self.paystack_secret_key.get_secret_value():
            missing.append("PAYSTACK_SECRET_KEY")
        if self.sms_gateway != "mnotify":
            missing.append("SMS_GATEWAY=mnotify")
        if not self.mnotify_api_key.get_secret_value():
            missing.append("MNOTIFY_API_KEY")
        if not self.supabase_sms_hook_secret.get_secret_value():
            missing.append("SUPABASE_SMS_HOOK_SECRET")
        if self.photo_store != "supabase":
            missing.append("PHOTO_STORE=supabase")
        if not self.supabase_secret_key.get_secret_value():
            missing.append("SUPABASE_SECRET_KEY")
        if self.classifier == "fake":
            missing.append("CLASSIFIER=http (or none)")
        if self.classifier == "http" and not (
            self.classifier_url.startswith("https://") and self.classifier_token.get_secret_value()
        ):
            missing.append("CLASSIFIER_URL (https) and CLASSIFIER_TOKEN")
        if self.ussd_provider:
            if len(self.ussd_webhook_token.get_secret_value()) < 32:
                missing.append("USSD_WEBHOOK_TOKEN (32+ characters)")
            if not self.ussd_code:
                missing.append("USSD_CODE")
        if any(
            not o.startswith(("https://", "http://localhost")) for o in self.cors_allowed_origins
        ):
            missing.append("CORS_ALLOWED_ORIGINS (https only, or http://localhost)")
        if missing:
            raise RuntimeError(f"{self.environment}: set {', '.join(missing)}")

    @property
    def jwks_url(self) -> str:
        return f"{self.supabase_url}/auth/v1/.well-known/jwks.json"

    @property
    def jwt_issuer(self) -> str:
        return f"{self.supabase_url}/auth/v1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
