# -*- coding: utf-8 -*-
"""Missed-call / mid-call SMS follow-up + inbound callback-timing replies."""

from __future__ import annotations

import logging
import re
import threading
from typing import Any, Dict, Optional, Set, Tuple

from django.conf import settings

logger = logging.getLogger(__name__)

# One follow-up SMS per Retell call_id (missed or mid-call).
_FOLLOWUP_SENT: Set[str] = set()
_FOLLOWUP_LOCK = threading.Lock()

# Phone → last outreach context for inbound Twilio replies.
_CALLBACK_PENDING: Dict[str, Dict[str, str]] = {}
_CALLBACK_LOCK = threading.Lock()

_KIND_NOT_ATTENDED = "not_attended"
_KIND_MID_CALL = "mid_call"

# Patient never connected / rejected / voicemail.
_NOT_ATTENDED_REASONS = frozenset(
    {
        "dial_no_answer",
        "dial_busy",
        "user_declined",
        "voicemail_reached",
        "dial_failed",
        "marked_as_spam",
        "network_blocked",
    }
)

# Call connected, then dropped / patient hung up mid-help.
_MID_CALL_REASONS = frozenset(
    {
        "user_hangup",
        "inactivity",
        "max_duration_reached",
        "error_no_audio_received",
        "error_asr",
        "error_retell",
        "error_unknown",
        "error_llm_websocket_lost_connection",
        "error_llm_websocket_runtime",
        "error_llm_websocket_open",
        "error_llm_websocket_corrupt_payload",
    }
)

# Intentional / successful endings — do not text.
_SKIP_REASONS = frozenset(
    {
        "agent_hangup",
        "call_transfer",
        "transfer_bridged",
        "user_requested_dnc",
        "call_take_over",
        "invalid_destination",
        "telephony_provider_permission_denied",
        "telephony_provider_unavailable",
        "sip_routing_error",
        "concurrency_limit_reached",
        "no_valid_payment",
        "credit_exhausted",
        "budget_reached",
        "scam_detected",
        "registered_call_timeout",
        "error_user_not_joined",
        "ivr_reached",
    }
)

_TIMING_LABELS = {
    "1": "Morning (9am–12pm)",
    "2": "Afternoon (12pm–5pm)",
    "3": "Evening (5pm–8pm)",
    "call": "Anytime",
    "yes": "Anytime",
}


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def _phone_key(phone: str) -> str:
    digits = _digits(phone)
    if len(digits) >= 10:
        return digits[-10:]
    return digits


def classify_outreach_kind(
    disconnection_reason: str,
    *,
    call_status: str = "",
    transcript: str = "",
) -> Optional[str]:
    """Return not_attended | mid_call | None (skip)."""
    reason = (disconnection_reason or "").strip().lower()
    status = (call_status or "").strip().lower()
    # Application already submitted → no reconnect SMS / not a mid-call drop.
    try:
        from form_filler.call_reporting import detect_application_submitted

        if detect_application_submitted(transcript):
            return None
    except Exception:
        pass
    if not reason:
        if status in ("not_connected", "error", "failed"):
            return _KIND_NOT_ATTENDED
        return None
    if reason in _SKIP_REASONS:
        return None
    if reason in _NOT_ATTENDED_REASONS or status == "not_connected":
        return _KIND_NOT_ATTENDED
    if reason in _MID_CALL_REASONS:
        # Very short / empty connect after ring can still be a hangup — treat as mid-call.
        return _KIND_MID_CALL
    # Unknown reason after a connected call with speech → mid-call safety net.
    if status == "ended" and (transcript or "").strip():
        return _KIND_MID_CALL
    return None


def _org_name() -> str:
    return (
        getattr(settings, "FORM_FILLER_ORG_NAME", "") or "Medicaid Assist"
    ).strip() or "Medicaid Assist"


def _video_link() -> str:
    return (getattr(settings, "FORM_FILLER_HOW_TO_VIDEO_LINK", "") or "").strip()


def _callback_options_block() -> str:
    return (
        "Want a callback when you're available? Reply with:\n"
        "1 - Morning (9am–12pm)\n"
        "2 - Afternoon (12pm–5pm)\n"
        "3 - Evening (5pm–8pm)\n"
        "Or reply CALL for anytime."
    )


def build_outreach_sms(
    kind: str,
    *,
    patient_name: str = "",
    video_link: str = "",
) -> str:
    org = _org_name()
    who = (patient_name or "").strip() or "there"
    link = (video_link or _video_link()).strip()
    video_line = (
        f"Watch this short how-to video: {link}"
        if link
        else "We can also text you a how-to video when we reconnect."
    )
    options = _callback_options_block()

    if kind == _KIND_MID_CALL:
        return (
            f"Hi {who}, this is Maya from {org}. "
            "Sorry — our call ended before we finished helping with your "
            "Apple Health / Medicare Savings application.\n\n"
            f"{video_line}\n\n"
            f"{options}"
        )

    return (
        f"Hi {who}, this is Maya from {org}. "
        "We tried to reach you about your Apple Health / Medicare Savings "
        "application, but the call wasn't answered or was declined.\n\n"
        f"{video_line}\n\n"
        f"{options}"
    )


def _patient_name_from_call(call: Dict[str, Any]) -> str:
    variables = call.get("retell_llm_dynamic_variables")
    if isinstance(variables, dict):
        for key in ("patient_name", "first_name", "name"):
            value = str(variables.get(key) or "").strip()
            if value and value.lower() != "there":
                return value
    metadata = call.get("metadata")
    if isinstance(metadata, dict):
        value = str(metadata.get("patient_name") or metadata.get("name") or "").strip()
        if value:
            return value
    return ""


def _remember_callback_pending(
    phone: str,
    *,
    kind: str,
    call_id: str,
    patient_name: str,
) -> None:
    key = _phone_key(phone)
    if not key:
        return
    with _CALLBACK_LOCK:
        _CALLBACK_PENDING[key] = {
            "kind": kind,
            "call_id": call_id or "",
            "patient_name": patient_name or "",
            "phone": phone,
        }


def maybe_send_call_outreach_sms(call: Dict[str, Any]) -> Dict[str, Any]:
    """Send missed/mid-call SMS once per call. Safe to call from webhook."""
    if not isinstance(call, dict) or not call:
        return {"ok": False, "skipped": True, "reason": "missing_call"}

    metadata = call.get("metadata") if isinstance(call.get("metadata"), dict) else {}
    source = str(metadata.get("source") or "").strip()
    # Only our Apple Health outbound calls (empty source allowed for older pins).
    if source and source != "form_filler_retell":
        return {"ok": False, "skipped": True, "reason": "wrong_source"}
    flow = str(metadata.get("flow") or "").strip()
    if flow and flow != "apple_health":
        return {"ok": False, "skipped": True, "reason": "wrong_flow"}

    call_id = str(call.get("call_id") or call.get("id") or "").strip()
    reason = str(call.get("disconnection_reason") or "").strip()
    status = str(call.get("call_status") or call.get("status") or "").strip()
    transcript = str(call.get("transcript") or "")
    kind = classify_outreach_kind(
        reason, call_status=status, transcript=transcript
    )
    if not kind:
        return {
            "ok": True,
            "skipped": True,
            "reason": "no_outreach",
            "disconnection_reason": reason,
        }

    if call_id:
        with _FOLLOWUP_LOCK:
            if call_id in _FOLLOWUP_SENT:
                return {"ok": True, "skipped": True, "reason": "already_sent"}
            _FOLLOWUP_SENT.add(call_id)

    from form_filler.retell_services import _phone_for_call, normalize_phone

    phone = normalize_phone(_phone_for_call(call))
    if not phone or len(_digits(phone)) < 10:
        if call_id:
            with _FOLLOWUP_LOCK:
                _FOLLOWUP_SENT.discard(call_id)
        return {"ok": False, "skipped": True, "reason": "missing_phone"}

    patient_name = _patient_name_from_call(call)
    body = build_outreach_sms(
        kind, patient_name=patient_name, video_link=_video_link()
    )

    from form_filler.sms import send_twilio_sms

    message_sid, err = send_twilio_sms(phone, body)
    if err or not message_sid:
        if call_id:
            with _FOLLOWUP_LOCK:
                _FOLLOWUP_SENT.discard(call_id)
        logger.warning(
            "Outreach SMS failed kind=%s call_id=%s err=%s",
            kind,
            call_id or "-",
            err,
        )
        return {"ok": False, "skipped": False, "reason": err or "sms_failed", "kind": kind}

    _remember_callback_pending(
        phone, kind=kind, call_id=call_id, patient_name=patient_name
    )
    try:
        from form_filler.call_reporting import mark_outreach_sms

        mark_outreach_sms(call_id, kind)
    except Exception:
        logger.exception("Call report outreach mark failed call_id=%s", call_id)
    logger.info(
        "Outreach SMS sent kind=%s call_id=%s phone_last4=%s",
        kind,
        call_id or "-",
        _digits(phone)[-4:],
    )
    return {
        "ok": True,
        "skipped": False,
        "kind": kind,
        "call_id": call_id,
        "message_sid": message_sid,
    }


def _parse_timing_choice(body: str) -> Optional[str]:
    text = (body or "").strip().lower()
    if not text:
        return None
    # Exact / leading choice.
    first = re.split(r"[\s,.;:]+", text, maxsplit=1)[0]
    if first in ("1", "2", "3"):
        return first
    if first in ("call", "yes", "yeah", "yep", "yup"):
        return "call" if first == "call" else "yes"
    if re.search(r"\bmorning\b", text):
        return "1"
    if re.search(r"\bafternoon\b", text):
        return "2"
    if re.search(r"\bevening\b", text):
        return "3"
    if re.search(r"\b(call\s*back|callback|any\s*time|anytime)\b", text):
        return "call"
    return None


def _pending_from_call_record(phone: str) -> Dict[str, str]:
    """
    Durable fallback when in-memory pending was lost (server reload).
    Match the latest outreach SMS for this phone that has no callback yet.
    """
    key = _phone_key(phone)
    if not key:
        return {}
    try:
        from form_filler.models import CallRecord
    except Exception:
        return {}
    last4 = key[-4:] if len(key) >= 4 else key
    qs = (
        CallRecord.objects.exclude(outreach_sms_kind="")
        .filter(callback_requested=False, phone_last4=last4)
        .order_by("-created_at")
    )
    for record in qs[:20]:
        if _phone_key(record.phone or "") == key:
            return {
                "kind": record.outreach_sms_kind or "",
                "call_id": record.call_id or "",
                "patient_name": record.patient_name or "",
                "phone": record.phone or phone,
            }
    return {}


def handle_inbound_callback_sms(
    *, from_number: str, body: str
) -> Tuple[str, Dict[str, Any]]:
    """
    Handle patient reply to outreach SMS.
    Returns (reply_text, meta). Empty reply_text = no SMS response needed.
    """
    from form_filler.retell_services import normalize_phone

    phone = normalize_phone(from_number)
    key = _phone_key(phone)
    choice = _parse_timing_choice(body)

    with _CALLBACK_LOCK:
        pending = dict(_CALLBACK_PENDING.get(key) or {})
    had_memory_pending = bool(pending)
    if not pending:
        pending = _pending_from_call_record(phone)

    if not pending:
        if choice:
            label = _TIMING_LABELS.get(choice, "Anytime")
            logger.info(
                "Inbound callback timing without pending outreach phone_last4=%s choice=%s",
                _digits(phone)[-4:] if phone else "-",
                choice,
            )
            return (
                f"Thanks — we noted {label} for a callback about your "
                f"Apple Health application. {_org_name()} will reach out."
            ), {"ok": True, "choice": choice, "had_pending": False}
        return (
            "Thanks for texting. Reply 1 (morning), 2 (afternoon), 3 (evening), "
            "or CALL if you'd like a callback about your Apple Health application."
        ), {"ok": True, "choice": None, "had_pending": False}

    if not choice:
        return (
            "Please reply with 1 (morning), 2 (afternoon), 3 (evening), "
            "or CALL for anytime."
        ), {
            "ok": True,
            "choice": None,
            "had_pending": True,
            "call_id": pending.get("call_id"),
        }

    label = _TIMING_LABELS.get(choice, "Anytime")
    who = (pending.get("patient_name") or "").strip() or "there"
    call_id = pending.get("call_id") or ""
    logger.info(
        "Callback requested phone_last4=%s call_id=%s choice=%s kind=%s memory=%s",
        _digits(phone)[-4:] if phone else "-",
        call_id or "-",
        choice,
        pending.get("kind") or "-",
        had_memory_pending,
    )
    with _CALLBACK_LOCK:
        _CALLBACK_PENDING.pop(key, None)
    try:
        from form_filler.call_reporting import mark_callback_request

        mark_callback_request(call_id, label)
    except Exception:
        logger.exception("Call report callback mark failed call_id=%s", call_id)

    return (
        f"Thanks {who}. We scheduled a callback for {label}. "
        f"{_org_name()} will call you then about your Apple Health application."
    ), {
        "ok": True,
        "choice": choice,
        "label": label,
        "had_pending": True,
        "call_id": call_id,
        "kind": pending.get("kind") or "",
        "from_memory": had_memory_pending,
    }


def reset_outreach_state_for_tests() -> None:
    """Clear in-memory state (unit tests only)."""
    with _FOLLOWUP_LOCK:
        _FOLLOWUP_SENT.clear()
    with _CALLBACK_LOCK:
        _CALLBACK_PENDING.clear()
