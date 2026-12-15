"""In-memory providers for tests and local development."""

import hashlib
import hmac
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from uuid import uuid4

from app.adapters.base import (
    ChargeStarted,
    ChargeState,
    Checkout,
    CheckoutStarted,
    Classification,
    DeliveryState,
    InvalidWebhook,
    MomoCharge,
    PaymentEvent,
    PaymentEventKind,
    ProviderError,
    RefundInfo,
    RefundState,
    SmsSent,
    Verdict,
    VerdictReason,
    VerifiedCharge,
    VerifyRequest,
)

FAKE_WEBHOOK_SECRET = b"fake-payment-webhook-secret"


@dataclass
class FakePaymentProvider:
    name: str = "fake"
    fee_percent: float = 1.95
    charges: dict[str, MomoCharge | Checkout] = field(default_factory=dict)
    states: dict[str, ChargeState] = field(default_factory=dict)
    refunds: list[tuple[str, int]] = field(default_factory=list)
    refund_states: dict[str, RefundState] = field(default_factory=dict)
    # The next call to the named method raises the error, then it works again.
    failures: dict[str, ProviderError] = field(default_factory=dict)

    async def start_momo_charge(self, charge: MomoCharge) -> ChargeStarted:
        self._maybe_fail("start_momo_charge")
        self.charges[charge.reference] = charge
        self.states.setdefault(charge.reference, ChargeState.PENDING)
        return ChargeStarted(
            charge.reference, ChargeState.PENDING, "Approve the prompt on your phone"
        )

    async def start_checkout(self, checkout: Checkout) -> CheckoutStarted:
        self._maybe_fail("start_checkout")
        self.charges[checkout.reference] = checkout
        self.states.setdefault(checkout.reference, ChargeState.PENDING)
        return CheckoutStarted(checkout.reference, f"ac_{checkout.reference}")

    async def submit_otp(self, reference: str, otp: str) -> ChargeStarted:
        self._maybe_fail("submit_otp")
        return ChargeStarted(reference, self.states.get(reference, ChargeState.PENDING))

    async def verify_charge(self, reference: str) -> VerifiedCharge:
        self._maybe_fail("verify_charge")
        charge = self.charges.get(reference)
        if charge is None:
            return VerifiedCharge(reference, ChargeState.FAILED, 0, 0, "GHS")
        state = self.states.get(reference, ChargeState.PENDING)
        fee = round(charge.amount_pesewas * self.fee_percent / 100)
        refunded = sum(a for ref, a in self.refunds if ref == reference) >= charge.amount_pesewas
        return VerifiedCharge(reference, state, charge.amount_pesewas, fee, "GHS", refunded)

    async def refund(self, reference: str, amount_pesewas: int) -> str:
        self._maybe_fail("refund")
        already = sum(a for ref, a in self.refunds if ref == reference)
        if already + amount_pesewas > self.charges[reference].amount_pesewas:
            raise ProviderError("refund exceeds the charge", retryable=False)
        self.refunds.append((reference, amount_pesewas))
        refund_id = f"refund-{len(self.refunds)}"
        self.refund_states[refund_id] = RefundState.PENDING
        return refund_id

    async def fetch_refund(self, refund_id: str) -> RefundInfo:
        self._maybe_fail("fetch_refund")
        reference, amount = self.refunds[int(refund_id.removeprefix("refund-")) - 1]
        return RefundInfo(refund_id, self.refund_states[refund_id], amount, "GHS", reference)

    def parse_webhook(self, body: bytes, headers: Mapping[str, str]) -> PaymentEvent:
        expected = hmac.new(FAKE_WEBHOOK_SECRET, body, hashlib.sha512).hexdigest()
        if not hmac.compare_digest(headers.get("x-fake-signature", "").encode(), expected.encode()):
            raise InvalidWebhook("bad signature")
        data = json.loads(body)
        return PaymentEvent(
            data["id"],
            PaymentEventKind(data["kind"]),
            data["reference"],
            data["kind"],
            data.get("object_id"),
        )

    # Test helpers ------------------------------------------------------------

    def settle(self, reference: str, state: ChargeState = ChargeState.SUCCEEDED) -> None:
        self.states[reference] = state

    def refund_outcome(self, refund_id: str, state: RefundState) -> tuple[bytes, dict[str, str]]:
        """Settle a refund and build the webhook announcing it."""
        self.refund_states[refund_id] = state
        reference = self.refunds[int(refund_id.removeprefix("refund-")) - 1][0]
        kind = (
            PaymentEventKind.REFUND_PROCESSED
            if state is RefundState.SUCCEEDED
            else PaymentEventKind.REFUND_FAILED
        )
        return self.webhook(kind, reference, object_id=refund_id)

    @staticmethod
    def webhook(
        kind: PaymentEventKind, reference: str, object_id: str | None = None
    ) -> tuple[bytes, dict[str, str]]:
        body = json.dumps(
            {"id": str(uuid4()), "kind": kind, "reference": reference, "object_id": object_id}
        ).encode()
        signature = hmac.new(FAKE_WEBHOOK_SECRET, body, hashlib.sha512).hexdigest()
        return body, {"x-fake-signature": signature}

    def _maybe_fail(self, method: str) -> None:
        if error := self.failures.pop(method, None):
            raise error


@dataclass
class DemoPaymentProvider(FakePaymentProvider):
    """Demo mode: every charge succeeds at once, so the household flow completes
    without real money (spec/features/demo-mode, DEMO-1). The settle path,
    ledger postings and refunds are the same as for any provider."""

    name: str = "demo"

    async def start_momo_charge(self, charge: MomoCharge) -> ChargeStarted:
        await super().start_momo_charge(charge)
        self.states[charge.reference] = ChargeState.SUCCEEDED
        return ChargeStarted(charge.reference, ChargeState.SUCCEEDED, "Payment simulated")

    async def start_checkout(self, checkout: Checkout) -> CheckoutStarted:
        started = await super().start_checkout(checkout)
        self.states[checkout.reference] = ChargeState.SUCCEEDED
        return started


@dataclass
class FakeSmsGateway:
    name: str = "fake"
    outbox: list[tuple[str, str]] = field(default_factory=list)
    states: dict[str, DeliveryState] = field(default_factory=dict)
    fail_next_send: bool = False

    async def send(self, to_e164: str, text: str) -> SmsSent:
        if self.fail_next_send:
            self.fail_next_send = False
            raise ProviderError("fake SMS outage")
        self.outbox.append((to_e164, text))
        message_id = f"sms-{len(self.outbox)}"
        self.states[message_id] = DeliveryState.QUEUED
        return SmsSent(message_id)

    async def delivery_state(self, provider_message_id: str) -> DeliveryState:
        return self.states.get(provider_message_id, DeliveryState.UNKNOWN)

    def messages_to(self, phone: str) -> list[str]:
        return [text for to, text in self.outbox if to == phone]


@dataclass
class FakePhotoStore:
    name: str = "fake"
    objects: dict[str, tuple[bytes, str]] = field(default_factory=dict)

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    async def signed_url(self, key: str, ttl_s: int) -> str:
        if key not in self.objects:
            raise ProviderError(f"fake photo store: no object {key}", retryable=False)
        return f"https://photos.test/{key}?expires_in={ttl_s}"

    async def delete(self, key: str) -> None:
        self.objects.pop(key, None)


@dataclass
class FakeClassifier:
    """Accepts with high confidence unless told otherwise. Queue answers, or
    exceptions to raise, with `answer` and `fail`."""

    name: str = "fake"
    requests: list[VerifyRequest] = field(default_factory=list)
    queued: list[tuple[Verdict, float, VerdictReason] | Exception] = field(default_factory=list)
    warmed: int = 0

    async def warm(self) -> None:
        self.warmed += 1

    async def verify(self, request: VerifyRequest) -> Classification:
        self.requests.append(request)
        next_up = self.queued.pop(0) if self.queued else (Verdict.ACCEPT, 0.97, VerdictReason.OK)
        if isinstance(next_up, Exception):
            raise next_up
        verdict, confidence, reason = next_up
        return Classification(request.verification_id, verdict, confidence, reason, "fake-1", 5)

    def answer(
        self, verdict: Verdict, confidence: float, reason: VerdictReason = VerdictReason.OK
    ) -> None:
        self.queued.append((verdict, confidence, reason))

    def fail(self, error: Exception) -> None:
        self.queued.append(error)
