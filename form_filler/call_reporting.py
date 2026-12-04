# -*- coding: utf-8 -*-
"""Upsert and summarize CallRecord rows from Retell / SMS events."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from django.db.models import Avg, Count
from django.utils import timezone

from form_filler.models import CallRecord

logger = logging.getLogger(__name__)


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def _ms_to_dt(value: Any) -> Optional[datetime]:
    try:
        ms = int(value)
    except (TypeError, ValueError):
        return None
    if ms <= 0:
        return None
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)


def _phone_from_call(call: Dict[str, Any]) -> str:
    variables = call.get("retell_llm_dynamic_variables")
    if isinstance(variables, dict):
        raw = str(variables.get("phone") or "").strip()
        if raw:
            return raw
    direction = str(call.get("direction") or "outbound").lower()
    if direction == "inbound":
        return str(call.get("from_number") or "")
    return str(call.get("to_number") or "")


def _name_from_call(call: Dict[str, Any]) -> str:
    variables = call.get("retell_llm_dynamic_variables")
    if isinstance(variables, dict):
        for key in ("patient_name", "first_name", "name"):
            value = str(variables.get(key) or "").strip()
            if value and value.lower() != "there":
                return value
    metadata = call.get("metadata") if isinstance(call.get("metadata"), dict) else {}
    return str(metadata.get("patient_name") or metadata.get("name") or "").strip()


def map_status(raw: str) -> str:
    key = (raw or "").strip().lower()
    if key in ("ended", "analyzed", "done", "completed"):
        return CallRecord.STATUS_COMPLETED
    if key in ("error", "failed", "not_connected"):
        return CallRecord.STATUS_FAILED
    if key in ("registered",):
        return CallRecord.STATUS_REGISTERED
    if key in ("ongoing", "in_progress", "connecting"):
        return CallRecord.STATUS_IN_PROGRESS
    return CallRecord.STATUS_IN_PROGRESS


# Filter groups shown in the reports UI (non-overlapping).
OUTCOME_FILTER_GROUPS = {
    "completed": (
        CallRecord.OUTCOME_COMPLETED,
        CallRecord.OUTCOME_ANSWERED,  # legacy overlap → treat as completed
    ),
    "dropped_mid_call": (CallRecord.OUTCOME_DROPPED,),
    "missed": (
        CallRecord.OUTCOME_NO_ANSWER,
        CallRecord.OUTCOME_DECLINED,
        CallRecord.OUTCOME_VOICEMAIL,
    ),
    "transferred": (CallRecord.OUTCOME_TRANSFERRED,),
    "failed": (CallRecord.OUTCOME_FAILED,),
    "in_progress": (CallRecord.OUTCOME_IN_PROGRESS,),
}


def outcome_filter_values(outcome: str) -> tuple:
    """Map a UI filter value to one or more stored outcome codes."""
    key = (outcome or "").strip()
    if not key:
        return ()
    if key in OUTCOME_FILTER_GROUPS:
        return OUTCOME_FILTER_GROUPS[key]
    return (key,)


def detect_application_submitted(transcript: str) -> bool:
    """True when the call reached Washington Connection submit / confirmation."""
    text = (transcript or "").lower()
    if not text:
        return False
    strong = (
        "your online application was submitted" in text
        or "online application was submitted" in text
        or "application was submitted" in text
        or "application has been submitted" in text
        or "successfully submitted" in text
        or (
            "confirmation page" in text
            and ("submitted" in text or "tracking number" in text)
        )
        or (
            "tracking number" in text
            and ("submitted" in text or "confirmation" in text or "print" in text)
        )
        or (
            "mywabenefits" in text
            and ("submitted" in text or "confirmation" in text or "tracking" in text)
        )
        or (
            "usually no interview is required" in text
            and ("tracking" in text or "confirmation" in text or "submitted" in text)
        )
    )
    if strong:
        return True
    # Member confirming submit near the end of a guided application.
    member_confirm = (
        "i submitted" in text
        or "i've submitted" in text
        or "ive submitted" in text
        or "we submitted" in text
        or "i have submitted" in text
        or "yes i submitted" in text
        or "yeah i submitted" in text
    )
    guided_submit = (
        "tap submit application" in text
        or "submit application" in text
        or "electronic signature" in text
        or "you're on the confirmation page" in text
        or "you are on the confirmation page" in text
    )
    return member_confirm and guided_submit


def map_outcome(
    *,
    status: str,
    disconnection_reason: str,
    transcript: str = "",
) -> str:
    reason = (disconnection_reason or "").strip().lower()
    st = (status or "").strip().lower()
    submitted = detect_application_submitted(transcript)
    if st in ("registered", "ongoing", "in_progress", "connecting") and not reason:
        return CallRecord.OUTCOME_IN_PROGRESS
    if reason == "call_transfer" or reason == "transfer_bridged":
        return CallRecord.OUTCOME_TRANSFERRED
    if reason in ("dial_no_answer", "dial_busy", "user_declined", "voicemail_reached"):
        # One "missed / no connect" bucket — avoid overlapping declined/voicemail/no-answer.
        return CallRecord.OUTCOME_NO_ANSWER
    if reason in ("user_hangup", "inactivity", "max_duration_reached"):
        # Finished submit then hung up / timed out → completed, not a mid-call drop.
        if submitted:
            return CallRecord.OUTCOME_COMPLETED
        return CallRecord.OUTCOME_DROPPED
    if reason == "agent_hangup":
        return CallRecord.OUTCOME_COMPLETED
    if reason.startswith("dial_") or reason in (
        "marked_as_spam",
        "network_blocked",
        "invalid_destination",
    ):
        return CallRecord.OUTCOME_FAILED
    if reason.startswith("error_") or st in ("error", "failed", "not_connected"):
        if st == "not_connected":
            return CallRecord.OUTCOME_NO_ANSWER
        return CallRecord.OUTCOME_FAILED
    # Ended with or without transcript → Completed (no separate Answered overlap).
    if st in ("ended", "analyzed", "completed"):
        return CallRecord.OUTCOME_COMPLETED
    return CallRecord.OUTCOME_UNKNOWN


def detect_renewal_status(transcript: str) -> str:
    """Infer renewal gate result from the call transcript."""
    text = (transcript or "").lower()
    if not text:
        return CallRecord.RENEWAL_UNKNOWN

    # First-person only — agent S2 also says "already applied/renewed".
    already_markers = (
        "i already renewed",
        "i have already renewed",
        "i already applied",
        "i have already applied",
        "yes i renewed",
        "yes i applied",
        "yes i already",
        "yeah i already",
        "yep i already",
        "i'm already covered",
        "im already covered",
        "i already did",
        "i already have",
    )
    needs_markers = (
        "not yet",
        "haven't renewed",
        "havent renewed",
        "haven't applied",
        "havent applied",
        "not renewed",
        "still need to",
        "i need to renew",
        "i still need help",
        "no i didn't",
        "no i didnt",
        "no i have not",
    )
    if any(m in text for m in already_markers):
        return CallRecord.RENEWAL_ALREADY
    if any(m in text for m in needs_markers):
        return CallRecord.RENEWAL_NEEDS

    # Help options offered → they still needed renewal help.
    # Do NOT use AI-consent phrases alone (consent now happens before renewal).
    offered_help = (
        "three ways we can do this" in text
        or "in three ways" in text
        or "which would you prefer" in text
        or "which option do you prefer" in text
        or "i'd be happy to help you with that" in text
    )
    if offered_help:
        return CallRecord.RENEWAL_NEEDS

    asked_renewal = (
        "completed your renewal through washington connection" in text
        or "completed your apple health renewal" in text
        or "apple health (medicaid) renewal" in text
        or "coverage on washington connection" in text
        or "already applied for or renewed" in text
        or "renewed your medicaid / apple health" in text
        or (
            "washington connection" in text
            and "renewal" in text
            and ("completed" in text or "already" in text)
        )
    )
    thanked = (
        "thank you for letting me know" in text
        or "great — thank you" in text
        or "great - thank you" in text
        or "that's great. thank you" in text
        or "thats great. thank you" in text
    )
    # Plain "yes" then end_call after renewal ask (no help options).
    if asked_renewal and thanked and not offered_help:
        return CallRecord.RENEWAL_ALREADY
    return CallRecord.RENEWAL_UNKNOWN


def detect_help_option(transcript: str, *, video_sent: bool = False) -> str:
    text = (transcript or "").lower()
    if (
        "form filler isn't available" in text
        or "ai form filler isn't available" in text
    ):
        return CallRecord.HELP_FORM_FILLER
    if "send_how_to_video" in text or "texted the how-to" in text or video_sent:
        return CallRecord.HELP_VIDEO
    if any(
        m in text
        for m in (
            "i'll guide you",
            "i will guide you",
            "tap next",
            "enter the zip",
            "washington connection",
            "apply now",
        )
    ):
        return CallRecord.HELP_GUIDE
    if any(
        m in text
        for m in (
            "transferring you now",
            "connecting you to",
            "connecting you with a real person",
            "live enrollment",
        )
    ):
        return CallRecord.HELP_LIVE_AGENT
    return CallRecord.HELP_NONE


def _transcript_preview(transcript: str, limit: int = 600) -> str:
    text = (transcript or "").strip()
    if len(text) <= limit:
        return text
    # Keep head + tail so late submit / confirmation language stays visible.
    head = max(120, (limit // 2) - 1)
    tail = max(120, limit - head - 1)
    return text[:head] + "…" + text[-tail:]


def upsert_call_record(
    *,
    call_id: str,
    patient_name: str = "",
    phone: str = "",
    status: str = "",
    disconnection_reason: str = "",
    duration_seconds: Optional[int] = None,
    started_at: Optional[datetime] = None,
    ended_at: Optional[datetime] = None,
    live_agent_name: str = "",
    direction: str = "outbound",
    transcript: str = "",
    video_sms_sent: Optional[bool] = None,
    wc_link_sms_sent: Optional[bool] = None,
    outreach_sms_kind: str = "",
    callback_requested: Optional[bool] = None,
    callback_timing: str = "",
    help_option: str = "",
    renewal_status: str = "",
) -> Optional[CallRecord]:
    call_id = (call_id or "").strip()
    if not call_id:
        return None

    defaults = {
        "patient_name": (patient_name or "").strip(),
        "phone": (phone or "").strip(),
        "phone_last4": _digits(phone)[-4:] if _digits(phone) else "",
        "direction": (direction or "outbound").strip() or "outbound",
        "live_agent_name": (live_agent_name or "").strip(),
    }
    record, _created = CallRecord.objects.get_or_create(
        call_id=call_id, defaults=defaults
    )

    if patient_name:
        record.patient_name = patient_name.strip()
    if phone:
        record.phone = phone.strip()
        record.phone_last4 = _digits(phone)[-4:] if _digits(phone) else record.phone_last4
    if live_agent_name:
        record.live_agent_name = live_agent_name.strip()
    if direction:
        record.direction = direction.strip()

    if status:
        record.status = map_status(status)
    if disconnection_reason:
        record.disconnection_reason = disconnection_reason.strip()

    if started_at:
        record.started_at = started_at
    if ended_at:
        record.ended_at = ended_at
    if duration_seconds is not None:
        record.duration_seconds = max(0, int(duration_seconds))
    elif record.started_at and record.ended_at:
        record.duration_seconds = max(
            0, int((record.ended_at - record.started_at).total_seconds())
        )

    if transcript:
        record.transcript_preview = _transcript_preview(transcript)

    if video_sms_sent is True:
        record.video_sms_sent = True
    if wc_link_sms_sent is True:
        record.wc_link_sms_sent = True
    if outreach_sms_kind:
        record.outreach_sms_kind = outreach_sms_kind
        if not record.outreach_sms_sent_at:
            record.outreach_sms_sent_at = timezone.now()
    if callback_requested is True:
        record.callback_requested = True
    if callback_timing:
        record.callback_timing = callback_timing.strip()

    # Prefer full transcript for detection; fall back to stored preview.
    detect_text = (transcript or "").strip() or record.transcript_preview

    if help_option:
        record.help_option = help_option
    elif not record.help_option:
        record.help_option = detect_help_option(
            detect_text, video_sent=record.video_sms_sent
        )

    if renewal_status:
        record.renewal_status = renewal_status
    elif transcript or not record.renewal_status:
        detected = detect_renewal_status(detect_text)
        if detected:
            record.renewal_status = detected

    record.outcome = map_outcome(
        status=status or record.status,
        disconnection_reason=record.disconnection_reason,
        transcript=detect_text,
    )
    # Soften: if transferred, keep that over answered.
    if record.disconnection_reason == "call_transfer":
        record.outcome = CallRecord.OUTCOME_TRANSFERRED
        record.help_option = CallRecord.HELP_LIVE_AGENT
    # Submitted application always wins over mid-call drop.
    elif detect_application_submitted(detect_text) and record.outcome in (
        CallRecord.OUTCOME_DROPPED,
        CallRecord.OUTCOME_UNKNOWN,
    ):
        record.outcome = CallRecord.OUTCOME_COMPLETED

    record.save()
    return record


def upsert_from_retell_call(call: Dict[str, Any]) -> Optional[CallRecord]:
    if not isinstance(call, dict) or not call:
        return None
    call_id = str(call.get("call_id") or call.get("id") or "").strip()
    if not call_id:
        return None

    metadata = call.get("metadata") if isinstance(call.get("metadata"), dict) else {}
    source = str(metadata.get("source") or "").strip()
    if source and source != "form_filler_retell":
        return None
    flow = str(metadata.get("flow") or "").strip()
    if flow and flow != "apple_health":
        return None

    phone = _phone_from_call(call)
    started = _ms_to_dt(call.get("start_timestamp"))
    ended = _ms_to_dt(call.get("end_timestamp"))
    duration = None
    if started and ended:
        duration = max(0, int((ended - started).total_seconds()))
    elif call.get("duration_ms") is not None:
        try:
            duration = max(0, int(call.get("duration_ms")) // 1000)
        except (TypeError, ValueError):
            duration = None

    variables = (
        call.get("retell_llm_dynamic_variables")
        if isinstance(call.get("retell_llm_dynamic_variables"), dict)
        else {}
    )
    return upsert_call_record(
        call_id=call_id,
        patient_name=_name_from_call(call),
        phone=phone,
        status=str(call.get("call_status") or call.get("status") or ""),
        disconnection_reason=str(call.get("disconnection_reason") or ""),
        duration_seconds=duration,
        started_at=started,
        ended_at=ended,
        live_agent_name=str(
            metadata.get("live_agent_name")
            or variables.get("live_agent_name")
            or ""
        ),
        direction=str(call.get("direction") or "outbound"),
        transcript=str(call.get("transcript") or ""),
    )


def mark_video_sms(call_id: str) -> None:
    if not call_id:
        return
    upsert_call_record(call_id=call_id, video_sms_sent=True, help_option=CallRecord.HELP_VIDEO)


def mark_wc_link_sms(call_id: str) -> None:
    if not call_id:
        return
    upsert_call_record(call_id=call_id, wc_link_sms_sent=True)


def mark_outreach_sms(call_id: str, kind: str) -> None:
    if not call_id:
        return
    upsert_call_record(call_id=call_id, outreach_sms_kind=kind)


def mark_callback_request(call_id: str, timing_label: str) -> None:
    if not call_id:
        return
    upsert_call_record(
        call_id=call_id,
        callback_requested=True,
        callback_timing=timing_label,
    )


def record_to_dict(record: CallRecord) -> Dict[str, Any]:
    return {
        "call_id": record.call_id,
        "patient_name": record.patient_name or "—",
        "phone": record.phone,
        "phone_last4": record.phone_last4,
        "status": record.status,
        "outcome": record.outcome,
        "outcome_label": record.outcome_label,
        "disconnection_reason": record.disconnection_reason,
        "duration_seconds": record.duration_seconds,
        "duration_label": _format_duration(record.duration_seconds),
        "help_option": record.help_option,
        "help_option_label": record.help_option_label,
        "renewal_status": record.renewal_status,
        "renewal_status_label": record.renewal_status_label,
        "video_sms_sent": record.video_sms_sent,
        "wc_link_sms_sent": record.wc_link_sms_sent,
        "outreach_sms_kind": record.outreach_sms_kind,
        "outreach_sms_sent_at": (
            record.outreach_sms_sent_at.isoformat() if record.outreach_sms_sent_at else ""
        ),
        "callback_requested": record.callback_requested,
        "callback_timing": record.callback_timing,
        "live_agent_name": record.live_agent_name,
        "direction": record.direction,
        "transcript_preview": record.transcript_preview,
        "started_at": record.started_at.isoformat() if record.started_at else "",
        "ended_at": record.ended_at.isoformat() if record.ended_at else "",
        "created_at": record.created_at.isoformat() if record.created_at else "",
        "updated_at": record.updated_at.isoformat() if record.updated_at else "",
    }


def _format_duration(seconds: Optional[int]) -> str:
    if seconds is None:
        return "—"
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    minutes, sec = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m {sec:02d}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02d}m"


def _pct(part: int, whole: int) -> float:
    if not whole:
        return 0.0
    return round((part / whole) * 100, 1)


def reports_summary(
    *,
    days: int = 7,
    outcome: str = "",
    renewal: str = "",
) -> Dict[str, Any]:
    days = max(1, min(int(days or 7), 90))
    since = timezone.now() - timedelta(days=days)
    qs = CallRecord.objects.filter(created_at__gte=since)
    outcome = (outcome or "").strip()
    renewal = (renewal or "").strip()
    outcome_values = outcome_filter_values(outcome)
    if outcome_values:
        qs = qs.filter(outcome__in=outcome_values)
    if renewal in {CallRecord.RENEWAL_ALREADY, CallRecord.RENEWAL_NEEDS}:
        qs = qs.filter(renewal_status=renewal)
    total = qs.count()
    by_outcome = {
        row["outcome"]: row["c"]
        for row in qs.values("outcome").annotate(c=Count("id"))
    }
    connected_outcomes = (
        CallRecord.OUTCOME_ANSWERED,
        CallRecord.OUTCOME_DROPPED,
        CallRecord.OUTCOME_TRANSFERRED,
        CallRecord.OUTCOME_COMPLETED,
    )
    no_connect_outcomes = (
        CallRecord.OUTCOME_NO_ANSWER,
        CallRecord.OUTCOME_DECLINED,
        CallRecord.OUTCOME_VOICEMAIL,
        CallRecord.OUTCOME_FAILED,
    )
    connected = qs.filter(outcome__in=connected_outcomes).count()
    no_connect = qs.filter(outcome__in=no_connect_outcomes).count()
    transfers = by_outcome.get(CallRecord.OUTCOME_TRANSFERRED, 0)
    dropped = by_outcome.get(CallRecord.OUTCOME_DROPPED, 0)
    completed = by_outcome.get(CallRecord.OUTCOME_COMPLETED, 0)
    answered = by_outcome.get(CallRecord.OUTCOME_ANSWERED, 0)
    help_chosen = qs.exclude(help_option="").count()
    already_renewed = qs.filter(
        renewal_status=CallRecord.RENEWAL_ALREADY
    ).count()
    needs_renewal = qs.filter(renewal_status=CallRecord.RENEWAL_NEEDS).count()
    video_sms = qs.filter(video_sms_sent=True).count()
    outreach_sms = qs.exclude(outreach_sms_kind="").count()
    outreach_missed = qs.filter(outreach_sms_kind="not_attended").count()
    outreach_mid = qs.filter(outreach_sms_kind="mid_call").count()
    callbacks = qs.filter(callback_requested=True).count()
    avg_duration = qs.exclude(duration_seconds__isnull=True).aggregate(
        avg=Avg("duration_seconds")
    ).get("avg")

    # Duration buckets for connected calls only.
    duration_qs = qs.exclude(duration_seconds__isnull=True).filter(
        outcome__in=connected_outcomes
    )
    duration_buckets = [
        {
            "key": "under_1m",
            "label": "< 1 min",
            "count": duration_qs.filter(duration_seconds__lt=60).count(),
        },
        {
            "key": "1_to_5m",
            "label": "1–5 min",
            "count": duration_qs.filter(
                duration_seconds__gte=60, duration_seconds__lt=300
            ).count(),
        },
        {
            "key": "5_to_15m",
            "label": "5–15 min",
            "count": duration_qs.filter(
                duration_seconds__gte=300, duration_seconds__lt=900
            ).count(),
        },
        {
            "key": "15m_plus",
            "label": "15+ min",
            "count": duration_qs.filter(duration_seconds__gte=900).count(),
        },
    ]

    # Daily volume (oldest → newest).
    day_map: Dict[str, Dict[str, int]] = {}
    for i in range(days - 1, -1, -1):
        day = (timezone.now() - timedelta(days=i)).date()
        day_map[day.isoformat()] = {
            "total": 0,
            "connected": 0,
            "not_connected": 0,
            "outreach_sms": 0,
            "callbacks": 0,
        }
    for row in qs.only(
        "created_at", "outcome", "outreach_sms_kind", "callback_requested"
    ):
        key = timezone.localtime(row.created_at).date().isoformat()
        if key not in day_map:
            continue
        day_map[key]["total"] += 1
        if row.outcome in connected_outcomes:
            day_map[key]["connected"] += 1
        elif row.outcome in no_connect_outcomes:
            day_map[key]["not_connected"] += 1
        if row.outreach_sms_kind:
            day_map[key]["outreach_sms"] += 1
        if row.callback_requested:
            day_map[key]["callbacks"] += 1
    daily = [
        {
            "date": key,
            "label": datetime.fromisoformat(key).strftime("%b %d"),
            **vals,
        }
        for key, vals in day_map.items()
    ]

    callback_timings = [
        {
            "timing": row["callback_timing"] or "Unspecified",
            "count": row["c"],
        }
        for row in qs.filter(callback_requested=True)
        .values("callback_timing")
        .annotate(c=Count("id"))
        .order_by("-c")
    ]

    funnel = [
        {"key": "dialed", "label": "Calls placed", "count": total},
        {"key": "connected", "label": "Connected", "count": connected},
        {
            "key": "help_chosen",
            "label": "Help path chosen",
            "count": help_chosen,
        },
        {
            "key": "good_end",
            "label": "Completed or transferred",
            "count": completed + transfers + answered,
        },
    ]

    return {
        "days": days,
        "total_calls": total,
        "connected": connected,
        "not_connected": no_connect,
        "connect_rate": _pct(connected, total),
        "transfer_rate": _pct(transfers, connected) if connected else 0.0,
        "drop_rate": _pct(dropped, connected) if connected else 0.0,
        "outreach_rate": _pct(outreach_sms, total),
        "callback_rate": _pct(callbacks, outreach_sms) if outreach_sms else 0.0,
        "transfers": transfers,
        "dropped_mid_call": dropped,
        "no_answer": by_outcome.get(CallRecord.OUTCOME_NO_ANSWER, 0),
        "declined": by_outcome.get(CallRecord.OUTCOME_DECLINED, 0),
        "voicemail": by_outcome.get(CallRecord.OUTCOME_VOICEMAIL, 0),
        "completed": completed,
        "answered": answered,
        "in_progress": by_outcome.get(CallRecord.OUTCOME_IN_PROGRESS, 0),
        "video_sms": video_sms,
        "wc_link_sms": qs.filter(wc_link_sms_sent=True).count(),
        "outreach_sms": outreach_sms,
        "outreach_not_attended": outreach_missed,
        "outreach_mid_call": outreach_mid,
        "callbacks_requested": callbacks,
        "help_chosen": help_chosen,
        "already_renewed": already_renewed,
        "needs_renewal": needs_renewal,
        "avg_duration_seconds": int(avg_duration) if avg_duration else None,
        "avg_duration_label": _format_duration(
            int(avg_duration) if avg_duration else None
        ),
        "funnel": funnel,
        "daily": daily,
        "duration_buckets": duration_buckets,
        "callback_timings": callback_timings,
        "by_outcome": [
            {
                "outcome": key,
                "label": dict(CallRecord.OUTCOME_CHOICES).get(key, key),
                "count": by_outcome.get(key, 0),
                "pct": _pct(by_outcome.get(key, 0), total),
            }
            for key, _label in CallRecord.OUTCOME_CHOICES
            if by_outcome.get(key)
        ],
        "by_help_option": [
            {
                "help_option": row["help_option"] or "",
                "label": dict(CallRecord.HELP_CHOICES).get(
                    row["help_option"] or "", "—"
                ),
                "count": row["c"],
                "pct": _pct(row["c"], total),
            }
            for row in qs.values("help_option").annotate(c=Count("id")).order_by("-c")
        ],
    }
