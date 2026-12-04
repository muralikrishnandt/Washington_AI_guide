# -*- coding: utf-8 -*-
"""Apple Health (Washington Connection) outbound Retell calls for form_filler."""

from __future__ import annotations

import logging
import os
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import requests
from django.conf import settings

from form_filler.apple_health_prompt import (
    APPLE_HEALTH_MAX_DURATION_MINUTES,
    _washington_connection_link,
)

logger = logging.getLogger(__name__)

_RETELL_BASE = "https://api.retellai.com"
_REGION_US = "us"
_REGION_IN = "in"
_FLOW_APPLE_HEALTH = "apple_health"
_SMS_SENT_CALLS: Set[str] = set()
_SMS_SENT_LOCK = threading.Lock()
_CALL_PHONES: Dict[str, str] = {}
_CALL_SMS_COUNTS: Dict[str, int] = {}
_CALL_VIDEO_SENT: Set[str] = set()
_CALL_TRANSFER_UNLOCKED: Set[str] = set()
_TRANSFER_UNLOCK_VAR = "live_agent_transfer_unlock"

# Soft yeses to AI consent / agreement — never treat as live-agent intent alone.
_AI_CONSENT_YES_PHRASES = frozenset(
    {
        "yes",
        "yeah",
        "yep",
        "yup",
        "ya",
        "ok",
        "okay",
        "sure",
        "fine",
        "alright",
        "all right",
        "mm",
        "mm yes",
        "mm hmm",
        "mm-hmm",
        "mhm",
        "uh huh",
        "uh-huh",
        "proceed",
        "go ahead",
        "continue",
        "ready",
        "yes we can",
        "yeah sure",
        "yes please",
        "okay proceed",
        "sure proceed",
        "comfortable",
        "i am comfortable",
        "im comfortable",
        "continue with you",
        "continue with ai",
    }
)
_AI_CONSENT_OFFERED_MARKERS = (
    "comfortable continuing with me as an ai",
    "comfortable continuing with me as an ai assistant",
    "are you comfortable continuing with me as an ai",
    "before we get started, are you comfortable",
    "continuing with me as an ai assistant",
    "comfortable continuing with me",
    "are you comfortable continuing",
)
_AI_CONSENT_DECLINE_MARKERS = (
    "not comfortable",
    "actually not",
    "not really",
    "i'd rather not",
    "id rather not",
    "prefer a person",
    "prefer the person",
    "prefer real",
    "no ai",
    "don't want ai",
    "dont want ai",
    "don't want to",
    "dont want to",
    "do not want to",
    "i don't want",
    "i dont want",
    "i do not want",
    "don't want an ai",
    "dont want an ai",
    "not with the ai",
    "not with ai",
    "no thank you",
    "no thanks",
    "real person",
    "real human",
    "actual person",
    "live agent",
    "live person",
    "talk to someone",
    "talk to a person",
    "talk to the real",
    "speak to someone",
    "speak to a person",
    "human",
    "connect me",
    "i want a person",
    "want a real person",
    "want the real person",
    "want to talk to",
    "want to speak to",
    "rather talk to",
    "rather speak to",
    "get me a person",
    "put me through",
    "customer service",
    "representative",
)
# "no problem" / "no worries" are soft YES — never treat as AI-consent decline.
_AI_CONSENT_SOFT_YES_WITH_NO = (
    "no problem",
    "no problems",
    "no worries",
    "no worry",
    "no issue",
    "no issues",
    "not a problem",
    "no big deal",
)
_LIVE_AGENT_MARKERS = (
    "live agent",
    "live person",
    "real person",
    "real human",
    "actual person",
    "human agent",
    "human please",
    "transfer me",
    "talk to someone",
    "talk to a person",
    "talk to the real",
    "speak to someone",
    "speak to a person",
    "want a real person",
    "want the real person",
    "want a person",
    "want an agent",
    "want a human",
    "rather talk to",
    "rather speak to",
    "get me a person",
    "put me through",
    "customer service",
    "representative",
    "option 1",
    "option one",
    "number 1",
    "number one",
    "connect me",
    "live help",
)
_S6_LIVE_CONFIRM_MARKERS = (
    "connect you with a live agent now",
    "do you want me to connect you with a live agent",
    "just to confirm — do you want me to connect",
    "just to confirm - do you want me to connect",
    "want me to connect you with a live agent",
)
_AFFIRMATIVE_EXACT = frozenset(
    {
        "yes",
        "yeah",
        "yep",
        "yup",
        "ya",
        "ok",
        "okay",
        "sure",
        "fine",
        "alright",
        "all right",
        "mm",
        "mm hmm",
        "mm-hmm",
        "mhm",
        "uh huh",
        "uh-huh",
        "please",
        "yes please",
        "yeah please",
        "go ahead",
        "proceed",
        "do it",
        "sounds good",
        "that works",
        "that's fine",
        "thats fine",
        "i do",
        "i am",
        "that's me",
        "thats me",
        "this is me",
        "speaking",
    }
)
_AFFIRMATIVE_PREFIXES = (
    "yes ",
    "yeah ",
    "yep ",
    "yup ",
    "ok ",
    "okay ",
    "sure ",
    "fine ",
    "alright ",
    "all right ",
    "please ",
    "go ahead",
    "sounds good",
    "that works",
)
_NEGATIVE_EXACT = frozenset(
    {
        "no",
        "nope",
        "nah",
        "no thank you",
        "no thanks",
        "actually not",
        "not really",
        "not yet",
        "never mind",
        "nevermind",
        "i don't",
        "i dont",
    }
)
_NEGATIVE_PREFIXES = (
    "no ",
    "nope ",
    "nah ",
    "not ",
    "don't ",
    "dont ",
    "do not ",
    "never ",
)
_HUMAN_HELP_VERBS = (
    "talk",
    "speak",
    "want",
    "prefer",
    "connect",
    "transfer",
    "put me",
    "get me",
    "switch",
    "give me",
)
_HUMAN_HELP_NOUNS = (
    "person",
    "human",
    "agent",
    "someone",
    "representative",
    "operator",
    "live",
)
_OPTIONS_OFFERED_MARKERS = (
    "three ways we can do this",
    "three ways",
    "which would you prefer",
    "which option do you prefer",
    "which option",
    "connect you with a live person who can walk you",
    "guide you step by step while you fill",
    "ai form filler that can enter",
    "enter the information into the application for you",
    "live person who can walk you through",
    "fill out the application yourself",
    "ai form filler",
)


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def _phone_last4(phone: str) -> str:
    digits = _digits(phone)
    return digits[-4:] if digits else ""


def format_country_code(raw: str) -> str:
    digits = _digits(raw or "")
    return f"+{digits}" if digits else ""


def resolve_dial_code(country_code: str = "") -> str:
    code = format_country_code(country_code)
    if code:
        return code
    default_cc = (getattr(settings, "DEFAULT_COUNTRY_CODE", None) or "+1").strip()
    if not default_cc.startswith("+"):
        default_cc = f"+{default_cc}"
    return default_cc or "+1"


def normalize_phone(raw: str, country_code: str = "") -> str:
    value = (raw or "").strip()
    if not value:
        return ""
    digits = _digits(value)
    if not digits:
        return ""
    cc = resolve_dial_code(country_code)
    cc_digits = _digits(cc)
    if value.startswith("+"):
        return f"+{digits}"
    if cc_digits and digits.startswith(cc_digits) and len(digits) >= 11:
        return f"+{digits}"
    if digits.startswith("91") and len(digits) >= 12:
        return f"+{digits}"
    if len(digits) == 10:
        return f"{cc}{digits}"
    if digits.startswith("1") and len(digits) == 11:
        if cc == "+1":
            return f"+{digits}"
        return f"{cc}{digits[1:]}"
    return f"+{digits}"


def detect_region(phone: str) -> str:
    digits = _digits(phone)
    if digits.startswith("91"):
        return _REGION_IN
    return _REGION_US


def _organization_name() -> str:
    return (
        _dotenv_get("FORM_FILLER_ORG_NAME")
        or getattr(settings, "FORM_FILLER_ORG_NAME", "")
        or "our care team"
    ).strip() or "our care team"


def _how_to_video_link() -> str:
    return (
        _dotenv_get("FORM_FILLER_HOW_TO_VIDEO_LINK")
        or getattr(settings, "FORM_FILLER_HOW_TO_VIDEO_LINK", "")
        or ""
    ).strip()


def _live_agent_name_fallback() -> str:
    """Optional .env fallback only — UI-provided name is preferred at call time."""
    return (
        _dotenv_get("LIVE_AGENT_NAME")
        or getattr(settings, "LIVE_AGENT_NAME", "")
        or ""
    ).strip()


def _live_agent_phone_fallback() -> str:
    """Optional .env fallback only — UI-provided phone is preferred at call time."""
    raw = (
        _dotenv_get("LIVE_AGENT_PHONE")
        or getattr(settings, "LIVE_AGENT_PHONE", "")
        or ""
    ).strip()
    return normalize_phone(raw) if raw else ""


def _verify_ssl() -> bool:
    return bool(getattr(settings, "RETELL_SSL_VERIFY", True))


def _dotenv_get(name: str) -> str:
    """Read a key from the project .env file (ignores os.environ / AWS overrides)."""
    env_path = Path(getattr(settings, "BASE_DIR", Path.cwd())) / ".env"
    if not env_path.exists():
        return ""
    try:
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            if key.strip() != name:
                continue
            return value.strip().strip("'").strip('"')
    except Exception:
        return ""
    return ""


def _api_key() -> str:
    from_env = _dotenv_get("RETELL_API_KEY")
    if from_env:
        return from_env
    key = (getattr(settings, "RETELL_API_KEY", "") or "").strip()
    if key:
        return key
    return (os.environ.get("RETELL_API_KEY") or "").strip()


def _headers() -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {_api_key()}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _retell_request(
    method: str,
    path: str,
    *,
    json_body: Optional[dict] = None,
    params: Optional[dict] = None,
) -> Tuple[int, Any, str]:
    try:
        resp = requests.request(
            method,
            f"{_RETELL_BASE}{path}",
            headers=_headers(),
            json=json_body,
            params=params,
            timeout=25,
            verify=_verify_ssl(),
        )
    except Exception as exc:
        logger.exception("Retell request failed method=%s path=%s", method, path)
        return 502, {}, str(exc)[:400]

    parsed: Any = {}
    try:
        parsed = resp.json() if resp.content else {}
    except Exception:
        parsed = {}

    err = ""
    if resp.status_code >= 400:
        if isinstance(parsed, dict):
            err = str(
                parsed.get("message")
                or parsed.get("error")
                or parsed.get("detail")
                or ""
            )[:400]
        err = err or (resp.text or f"HTTP {resp.status_code}")[:400]
        logger.warning(
            "Retell rejected method=%s path=%s status=%s err=%s",
            method,
            path,
            resp.status_code,
            err,
        )
    return resp.status_code, parsed, err


def _as_list(parsed: Any) -> List[Dict[str, Any]]:
    if isinstance(parsed, list):
        return [item for item in parsed if isinstance(item, dict)]
    if isinstance(parsed, dict):
        for key in ("items", "data", "phone_numbers", "agents", "llms"):
            inner = parsed.get(key)
            if isinstance(inner, list):
                return [item for item in inner if isinstance(item, dict)]
    return []


def _phone_of(item: Dict[str, Any]) -> str:
    return str(
        item.get("phone_number") or item.get("number") or item.get("from_number") or ""
    ).strip()


def _agent_id_of(item: Dict[str, Any]) -> str:
    return str(item.get("agent_id") or item.get("id") or "").strip()


def _llm_id_of(item: Dict[str, Any]) -> str:
    engine = item.get("response_engine")
    if isinstance(engine, dict):
        return str(engine.get("llm_id") or "").strip()
    return str(item.get("llm_id") or "").strip()


def _list_phone_numbers() -> List[Dict[str, Any]]:
    for path in ("/v2/list-phone-numbers", "/list-phone-numbers"):
        status_code, parsed, _err = _retell_request(
            "GET", path, params={"limit": 50}
        )
        if status_code < 400:
            return _as_list(parsed)
    return []


def _resolve_from_number() -> Tuple[str, str]:
    configured = (
        _dotenv_get("FORM_FILLER_FROM_NUMBER")
        or _dotenv_get("RETELL_FROM_NUMBER")
        or getattr(settings, "FORM_FILLER_FROM_NUMBER", "")
        or getattr(settings, "RETELL_FROM_NUMBER", "")
        or ""
    ).strip()
    if configured:
        return configured, ""
    owned = [phone for phone in (_phone_of(item) for item in _list_phone_numbers()) if phone]
    if owned:
        return owned[0], ""
    return "", (
        "No Retell from-number available. Set FORM_FILLER_FROM_NUMBER "
        "or RETELL_FROM_NUMBER, or buy a Retell number in the dashboard."
    )


def _allow_india_outbound(from_number: str) -> None:
    if not from_number:
        return
    encoded = requests.utils.quote(from_number, safe="")
    payload = {"allowed_outbound_country_list": ["US", "CA", "IN"]}
    for path in (
        f"/update-phone-number/{from_number}",
        f"/update-phone-number/{encoded}",
    ):
        status_code, _parsed, err = _retell_request("PATCH", path, json_body=payload)
        if status_code >= 400:
            status_code, _parsed, err = _retell_request(
                "POST", path, json_body=payload
            )
        if status_code < 400:
            logger.info("Retell number %s allowed outbound IN", from_number)
            return
        logger.warning("Retell could not enable IN on %s: %s", from_number, err)


def _public_base_url() -> str:
    return (getattr(settings, "BACKEND_URL", "") or "").strip().rstrip("/")


def _retell_webhook_url() -> str:
    """Public URL Retell should POST call_ended / call_analyzed to."""
    explicit = (
        _dotenv_get("FORM_FILLER_WEBHOOK_URL")
        or getattr(settings, "FORM_FILLER_WEBHOOK_URL", "")
        or ""
    ).strip()
    if explicit:
        return explicit
    base = _public_base_url()
    return f"{base}/api/form-filler/retell-webhook/" if base else ""


def _deliver_link_sms(
    phone: str,
    call_id: str = "",
    *,
    force: bool = False,
    message: str,
    log_label: str = "Onboarding link",
) -> Tuple[bool, str]:
    phone = normalize_phone(phone)
    if not phone or len(_digits(phone)) < 10:
        return False, "missing phone"
    key = f"{log_label}:{call_id or phone}"
    with _SMS_SENT_LOCK:
        if not force and key in _SMS_SENT_CALLS:
            return True, "already sent"
        _SMS_SENT_CALLS.add(key)

    from form_filler.sms import send_twilio_sms

    message_sid, err = send_twilio_sms(phone, message)
    if message_sid and not err:
        logger.info(
            "%s SMS sent phone_last4=%s call_id=%s force=%s",
            log_label,
            _phone_last4(phone),
            call_id or "-",
            force,
        )
        return True, ""

    with _SMS_SENT_LOCK:
        _SMS_SENT_CALLS.discard(key)
    logger.warning(
        "%s SMS failed phone_last4=%s err=%s",
        log_label,
        _phone_last4(phone),
        err,
    )
    return False, err or "sms failed"


def _deliver_washington_connection_sms(
    phone: str, call_id: str = "", *, force: bool = False
) -> Tuple[bool, str]:
    org = _organization_name()
    message = (
        f"{org}: tap this Washington Connection link to apply for Apple Health: "
        + _washington_connection_link()
    )
    return _deliver_link_sms(
        phone,
        call_id,
        force=force,
        message=message,
        log_label="Washington Connection link",
    )


def _deliver_how_to_video_sms(
    phone: str, call_id: str = "", *, force: bool = False
) -> Tuple[bool, str]:
    link = _how_to_video_link()
    if not link:
        return False, "How-to video link is not configured."
    org = _organization_name()
    message = (
        f"{org}: Here's your how-to video for applying on Washington Connection. "
        f"Tap to watch: {link}"
    )
    return _deliver_link_sms(
        phone,
        call_id,
        force=force,
        message=message,
        log_label="How-to video link",
    )


def _phone_for_call(call: Dict[str, Any]) -> str:
    call_id = str(call.get("call_id") or "")
    if call_id and call_id in _CALL_PHONES:
        return _CALL_PHONES[call_id]
    variables = call.get("retell_llm_dynamic_variables")
    raw = ""
    if isinstance(variables, dict):
        raw = str(variables.get("phone") or "")
    if not raw:
        direction = str(call.get("direction") or "outbound").lower()
        raw = str(
            call.get("from_number")
            if direction == "inbound"
            else call.get("to_number")
            or ""
        )
    return normalize_phone(raw)


def _function_base_url() -> str:
    return _public_base_url()


def _link_sms_tool(
    *,
    name: str,
    description: str,
    execution_message: str = "I'm texting the link to this phone now.",
) -> Dict[str, Any]:
    public = _function_base_url()
    url = f"{public}/api/form-filler/retell-function/" if public else ""
    tool: Dict[str, Any] = {
        "type": "custom",
        "name": name,
        "description": description,
        "speak_during_execution": True,
        "speak_after_execution": True,
        "execution_message_type": "static_text",
        "execution_message_description": execution_message,
        "parameters": {
            "type": "object",
            "properties": {
                "resend": {
                    "type": "boolean",
                    "description": (
                        "Set true only when they already got a text but did not "
                        "receive the link and need it sent again."
                    ),
                }
            },
            "required": [],
        },
    }
    if url:
        tool["url"] = url
    return tool


def _send_washington_connection_link_sms_tool() -> Dict[str, Any]:
    return _link_sms_tool(
        name="send_washington_connection_link_sms",
        description=(
            "Text the Washington Connection link to this phone. "
            "Call when the patient clearly asks for the link / a text / "
            "'send me the link' / says they do not have it — at ANY time in the "
            "call, even before they choose a help option. Also call after you asked "
            "S13 on the AI-guide path and they said they need a text, or for one "
            "resend if the text did not arrive. "
            "Do NOT call automatically at intro with no ask. Do NOT call in the same "
            "turn as S13 before they answer. If they already have the link, do NOT "
            "call — tell them to open it. On success: SAY EXACTLY S15. Do not hang up."
        ),
        execution_message=(
            "I'm texting the Washington Connection link to this phone now. "
            "Stay with me."
        ),
    )


def _send_how_to_video_sms_tool() -> Dict[str, Any]:
    return _link_sms_tool(
        name="send_how_to_video_sms",
        description=(
            "Text the how-to video link to this phone. Call ONLY when the caller "
            "chooses help option 2 (video / watch a video / send the video link). "
            "Do not call for option 1, 3, or 4. Do not call automatically at intro. "
            "On success: confirm you texted the video, then ASK if they will continue "
            "on their own or want another option. Do NOT end_call until they say they "
            "will do it themselves / need no more help."
        ),
        execution_message=(
            "I'm texting the how-to video link to this phone now. Stay with me."
        ),
    )


def _normalize_utterance(text: str) -> str:
    cleaned = (text or "").lower().replace(".", " ").replace(",", " ")
    cleaned = cleaned.replace("!", " ").replace("?", " ")
    return " ".join(cleaned.split())


def _fetch_call_detail(call_id: str) -> Dict[str, Any]:
    call_id = (call_id or "").strip()
    if not call_id:
        return {}
    status_code, parsed, err = _retell_request("GET", f"/v2/get-call/{call_id}")
    if status_code >= 400 or not isinstance(parsed, dict):
        logger.warning(
            "get-call failed call_id=%s status=%s err=%s",
            call_id,
            status_code,
            err or "unknown",
        )
        return {}
    return parsed


def _transcript_entries(call_detail: Dict[str, Any]) -> List[Dict[str, Any]]:
    entries = call_detail.get("transcript_with_tool_calls")
    if isinstance(entries, list) and entries:
        return [e for e in entries if isinstance(e, dict)]
    entries = call_detail.get("transcript_object")
    if isinstance(entries, list) and entries:
        return [e for e in entries if isinstance(e, dict)]
    plain = str(call_detail.get("transcript") or "").strip()
    if plain:
        return _entries_from_plain_transcript(plain)
    return []


def _entries_from_plain_transcript(transcript: str) -> List[Dict[str, Any]]:
    """Parse Retell plain 'Agent:/User:' transcript when object lists are empty mid-call."""
    entries: List[Dict[str, Any]] = []
    role = ""
    buf: List[str] = []
    for raw_line in (transcript or "").splitlines():
        line = raw_line.strip()
        lower = line.lower()
        next_role = ""
        rest = line
        if lower.startswith("agent:"):
            next_role = "agent"
            rest = line.split(":", 1)[1].strip() if ":" in line else ""
        elif lower.startswith("user:"):
            next_role = "user"
            rest = line.split(":", 1)[1].strip() if ":" in line else ""
        if next_role:
            if role and buf:
                entries.append({"role": role, "content": " ".join(buf).strip()})
            role = next_role
            buf = [rest] if rest else []
            continue
        if role and line:
            buf.append(line)
    if role and buf:
        entries.append({"role": role, "content": " ".join(buf).strip()})
    return entries


def _transcript_richness(entries: List[Dict[str, Any]]) -> Tuple[int, int]:
    users = sum(
        1
        for e in entries
        if str(e.get("role") or "") == "user" and str(e.get("content") or "").strip()
    )
    return users, len(entries)


def _pick_richest_transcript_entries(
    *sources: Any,
) -> List[Dict[str, Any]]:
    """Prefer whichever live source actually has user turns (get-call can lag)."""
    best: List[Dict[str, Any]] = []
    best_score = (-1, -1)
    for source in sources:
        if isinstance(source, list):
            entries = [e for e in source if isinstance(e, dict)]
        elif isinstance(source, dict):
            entries = _transcript_entries(source)
        else:
            continue
        score = _transcript_richness(entries)
        if score > best_score:
            best = entries
            best_score = score
    return best


def _last_user_utterance(entries: List[Dict[str, Any]]) -> str:
    for entry in reversed(entries):
        if str(entry.get("role") or "") == "user":
            return str(entry.get("content") or "").strip()
    return ""


def _agent_utterances_all(entries: List[Dict[str, Any]]) -> List[str]:
    return [
        str(e.get("content") or "").strip()
        for e in entries
        if str(e.get("role") or "") == "agent" and str(e.get("content") or "").strip()
    ]


def _agent_utterances_before_last_user(entries: List[Dict[str, Any]]) -> List[str]:
    last_user_idx = -1
    for idx in range(len(entries) - 1, -1, -1):
        if str(entries[idx].get("role") or "") == "user":
            last_user_idx = idx
            break
    if last_user_idx < 0:
        # Mid-call get-call often returns agent turns before the latest user lands.
        return _agent_utterances_all(entries)
    return [
        str(e.get("content") or "").strip()
        for e in entries[:last_user_idx]
        if str(e.get("role") or "") == "agent" and str(e.get("content") or "").strip()
    ]


def _agent_utterances_after_last_user(entries: List[Dict[str, Any]]) -> List[str]:
    last_user_idx = -1
    for idx in range(len(entries) - 1, -1, -1):
        if str(entries[idx].get("role") or "") == "user":
            last_user_idx = idx
            break
    if last_user_idx < 0:
        return []
    return [
        str(e.get("content") or "").strip()
        for e in entries[last_user_idx + 1 :]
        if str(e.get("role") or "") == "agent" and str(e.get("content") or "").strip()
    ]


def _live_transfer_gate_needs_retry(entries: List[Dict[str, Any]]) -> bool:
    """True when Retell likely has a newer user turn that get-call has not published yet."""
    user_text = _last_user_utterance(entries)
    agent_all = _agent_utterances_all(entries)
    agent_after = _agent_utterances_after_last_user(entries)
    if not agent_all:
        return True
    if not user_text:
        return True
    # Consent / options asked after the last captured user → waiting on their reply.
    if _ai_consent_was_offered(agent_after) and not _options_were_offered(agent_all):
        return True
    if _options_were_offered(agent_after):
        return True
    return False


def _is_negative(user_text: str, already_normalized: bool = False) -> bool:
    """Broad no / decline detection (not limited to the single word 'no')."""
    compact = user_text if already_normalized else _normalize_utterance(user_text)
    if not compact:
        return False
    if any(s in compact for s in _AI_CONSENT_SOFT_YES_WITH_NO):
        return False
    if compact in _NEGATIVE_EXACT:
        return True
    if any(compact.startswith(p) for p in _NEGATIVE_PREFIXES):
        return True
    if any(
        m in compact
        for m in (
            "not really",
            "actually not",
            "rather not",
            "don't want",
            "dont want",
            "do not want",
            "no thank",
            "no thanks",
        )
    ):
        return True
    return False


def _is_affirmative(user_text: str) -> bool:
    """Broad yes / agreement detection for yes-no gates (S6, English, etc.)."""
    compact = _normalize_utterance(user_text)
    if not compact:
        return False
    # Prefer soft-yes phrases ("yeah no problem") over bare negatives.
    if any(s in compact for s in _AI_CONSENT_SOFT_YES_WITH_NO):
        return True
    # "No, I want a person" is a decline, not a yes — even if other words appear.
    if _is_negative(compact, already_normalized=True) and not compact.startswith(
        _AFFIRMATIVE_PREFIXES
    ):
        return False
    if compact in _AFFIRMATIVE_EXACT or compact in _AI_CONSENT_YES_PHRASES:
        return True
    if any(compact.startswith(p) for p in _AFFIRMATIVE_PREFIXES):
        return True
    return False


def _wants_human_help(user_text: str) -> bool:
    """True when wording asks for a real person / live agent (any common phrasing)."""
    compact = _normalize_utterance(user_text)
    if not compact:
        return False
    if any(m in compact for m in _LIVE_AGENT_MARKERS):
        return True
    if any(m in compact for m in _AI_CONSENT_DECLINE_MARKERS) and any(
        n in compact for n in _HUMAN_HELP_NOUNS
    ):
        return True
    has_verb = any(v in compact for v in _HUMAN_HELP_VERBS)
    has_noun = any(n in compact for n in _HUMAN_HELP_NOUNS)
    if has_verb and has_noun:
        return True
    if "not" in compact and "ai" in compact:
        return True
    if "instead of" in compact and "ai" in compact:
        return True
    return False


def _s6_live_confirm_was_offered(agent_utterances: List[str]) -> bool:
    blob = " ".join(_normalize_utterance(u) for u in agent_utterances if u)
    if not blob:
        return False
    return any(m in blob for m in _S6_LIVE_CONFIRM_MARKERS)


def _evaluate_live_agent_transfer_gate(
    entries: List[Dict[str, Any]],
) -> Tuple[bool, str, bool, bool, bool, bool]:
    """Return approved, user_text, options_ok, live_ok, consent_offered, consent_declined."""
    user_text = _last_user_utterance(entries)
    agent_before = _agent_utterances_before_last_user(entries)
    options_ok = _options_were_offered(agent_before)
    live_ok = _is_live_agent_choice(user_text)
    consent_offered = _ai_consent_was_offered(agent_before)
    consent_declined = _is_ai_consent_decline(user_text)
    # Mid-call S6 "yes" / "sure" is enough — do not require repeating "live agent".
    s6_yes = _s6_live_confirm_was_offered(agent_before) and _is_affirmative(user_text)
    approved = (
        (consent_offered and consent_declined and not options_ok)
        or (options_ok and live_ok)
        or s6_yes
    )
    return approved, user_text, options_ok, live_ok, consent_offered, consent_declined


def _options_were_offered(agent_texts: List[str]) -> bool:
    joined = _normalize_utterance(" ".join(agent_texts))
    if not joined:
        return False
    hits = sum(1 for marker in _OPTIONS_OFFERED_MARKERS if marker in joined)
    has_menu = (
        ("live person" in joined or "live agent" in joined)
        and ("guide" in joined or "step by step" in joined)
        and ("form filler" in joined or "enter the information" in joined)
        and ("three" in joined or "ways" in joined or "prefer" in joined)
    )
    return has_menu or hits >= 3


def _is_live_agent_choice(user_text: str) -> bool:
    compact = _normalize_utterance(user_text)
    if not compact:
        return False
    # Bare yes/okay after options is NOT option 1 — they must show live-agent intent.
    # (Mid-call S6 yes is handled separately in the transfer gate.)
    if compact in _AI_CONSENT_YES_PHRASES or compact in _AFFIRMATIVE_EXACT:
        if not _wants_human_help(compact):
            return False
    if compact in {
        "1",
        "one",
        "option 1",
        "option one",
        "number 1",
        "number one",
        "the first one",
        "first option",
        "first one",
        "first",
        "the first",
    }:
        return True
    if compact.startswith(("first ", "the first ")):
        return True
    return _wants_human_help(compact)


def _ai_consent_was_offered(agent_utterances: List[str]) -> bool:
    blob = " ".join(_normalize_utterance(u) for u in agent_utterances if u)
    if not blob:
        return False
    return any(m in blob for m in _AI_CONSENT_OFFERED_MARKERS)


def _is_ai_consent_decline(user_text: str) -> bool:
    """True when caller declines continuing with the AI (route to live person)."""
    compact = _normalize_utterance(user_text)
    if not compact:
        return False
    # Soft yeses that contain "no" (e.g. "yeah no problem") are NOT declines.
    if any(s in compact for s in _AI_CONSENT_SOFT_YES_WITH_NO):
        return False
    if compact in _AI_CONSENT_YES_PHRASES or (
        _is_affirmative(compact) and not _wants_human_help(compact) and not _is_negative(compact)
    ):
        return False
    if _is_negative(compact):
        return True
    if any(m in compact for m in _AI_CONSENT_DECLINE_MARKERS):
        return True
    # Any clear ask for a real person counts as declining the AI.
    if _wants_human_help(compact):
        return True
    return False


def _destination_phone_from_call(call_detail: Dict[str, Any], call: Dict[str, Any]) -> str:
    for source in (
        call_detail.get("retell_llm_dynamic_variables"),
        call_detail.get("metadata"),
        (call or {}).get("retell_llm_dynamic_variables"),
        (call or {}).get("metadata"),
    ):
        if not isinstance(source, dict):
            continue
        raw = str(source.get("live_agent_phone") or "").strip()
        if raw:
            normalized = normalize_phone(raw)
            if normalized:
                return normalized
    return _live_agent_phone_fallback()


def _unlock_live_transfer(call_id: str, destination: str) -> Tuple[bool, str]:
    call_id = (call_id or "").strip()
    destination = (destination or "").strip()
    if not call_id:
        return False, "missing call_id"
    if not destination:
        return False, "missing live agent phone"
    status_code, _parsed, err = _retell_request(
        "PATCH",
        f"/v2/update-live-call/{call_id}",
        json_body={
            "fields_to_override": {
                "override_dynamic_variables": {
                    _TRANSFER_UNLOCK_VAR: destination,
                }
            }
        },
    )
    if status_code >= 400:
        logger.warning(
            "unlock live transfer failed call_id=%s status=%s err=%s",
            call_id,
            status_code,
            err or "unknown",
        )
        return False, err or f"HTTP {status_code}"
    _CALL_TRANSFER_UNLOCKED.add(call_id)
    logger.info(
        "Live transfer unlocked call_id=%s dest_last4=%s",
        call_id,
        _phone_last4(destination),
    )
    return True, ""


_TRANSFER_ACK_LINE = (
    "I'm transferring you to a live agent who will help you. Please stay on the line."
)


def _request_live_agent_transfer_tool() -> Dict[str, Any]:
    """Server-side gate — verifies transcript, then unlocks transfer destination."""
    public = _function_base_url()
    url = f"{public}/api/form-filler/retell-function/" if public else ""
    tool: Dict[str, Any] = {
        "type": "custom",
        "name": "request_live_agent_transfer",
        "description": (
            "Required BEFORE transfer_to_live_agent. "
            "FIRST say the transfer acknowledgment (S7/S7a) so the caller is not "
            "left in silence, THEN call this tool in the same turn. "
            "Allowed when: "
            "(1) AI-consent NO — any decline / ask for a real person; "
            "(2) after options they chose live agent / option 1 / real person; "
            "(3) mid-call after S6 yes/sure/okay. "
            "NEVER call this after yes to AI consent — that yes only unlocks renewal. "
            "If ok=false: do NOT transfer; follow the rejection message. "
            "If ok=true: IMMEDIATELY call transfer_to_live_agent — no wait, no re-ask."
        ),
        # Backup acknowledgment while the gate/unlock runs (covers any LLM delay).
        "speak_during_execution": True,
        "speak_after_execution": False,
        "execution_message_type": "static_text",
        "execution_message_description": _TRANSFER_ACK_LINE,
        # No LLM-supplied flags — the model previously lied about choice text.
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    }
    if url:
        tool["url"] = url
    return tool


def _transfer_to_live_agent_tool() -> Dict[str, Any]:
    """Retell cold transfer — destination stays locked until server unlocks it."""
    return {
        "type": "transfer_call",
        "name": "transfer_to_live_agent",
        "description": (
            f"Complete the live-agent handoff to {{{_TRANSFER_UNLOCK_VAR}}}. "
            "Call this ONLY immediately after request_live_agent_transfer returned "
            "ok=true. The destination is locked until that tool unlocks it — calling "
            "this earlier will fail. "
            "NEVER call this after yes to AI consent. "
            "NEVER say the live agent's personal name. "
            "You should already have said S7/S7a before the gate tool; this tool "
            "also speaks a brief stay-on-the-line line while connecting. "
            "If this fails, follow the rejection path — do NOT claim you are connecting."
        ),
        "transfer_destination": {
            "type": "predefined",
            "number": "{{" + _TRANSFER_UNLOCK_VAR + "}}",
        },
        "transfer_option": {
            "type": "cold_transfer",
            "show_transferee_as_caller": False,
        },
        # Speak during dial so the connect wait is not silent.
        "speak_during_execution": True,
        "execution_message_type": "static_text",
        "execution_message_description": (
            "Please stay on the line while I connect you."
        ),
    }


_GOODBYE_LINE = (
    "That's great. Thank you for letting me know. Have a wonderful day. Goodbye."
)


def _end_call_tool() -> Dict[str, Any]:
    return {
        "type": "end_call",
        "name": "end_call",
        "description": (
            "End the phone call now. REQUIRED when the caller already completed "
            "their Apple Health renewal (yes / I already renewed / already done) "
            "AFTER the renewal question — call this in that SAME turn. "
            "Also use after wrong person handled, final goodbye after submit, or "
            "Attention popup confirmed No (not 65+/blind/disabled). "
            "FORBIDDEN during AI-guide form guidance for ordinary Yes/done/clicked "
            "replies, ZIP, Your Needs MSP check, or Attention Yes. "
            "Do NOT call this for soft yeses to AI consent such as mm, "
            "mm-hmm, uh-huh, mm yes, okay, sure, proceed — those go to the renewal check. "
            "Do NOT call this on renewal-check NO (not yet renewed) — speak the three options. "
            "Do NOT call this on AI-consent NO — that path transfers to a live person. "
            "IMPORTANT: Do not speak a separate goodbye — call this tool and it will "
            f"say exactly: '{_GOODBYE_LINE}' "
            "Never call while an SMS is sending or while transferring."
        ),
        "speak_during_execution": True,
        "execution_message_type": "static_text",
        "execution_message_description": _GOODBYE_LINE,
    }


def _hang_up_call_tool() -> Dict[str, Any]:
    """Custom tool: speak goodbye, then force-stop the Retell call via API."""
    public = _function_base_url()
    url = f"{public}/api/form-filler/retell-function/" if public else ""
    tool: Dict[str, Any] = {
        "type": "custom",
        "name": "hang_up_call",
        "description": (
            "Force hang up if end_call did not run. Backup for already-renewed "
            "or final goodbye. Prefer end_call first when they already completed renewal. "
            f"This tool says '{_GOODBYE_LINE}' then ends the call. "
            "Never call while texting or transferring. "
            "FORBIDDEN on AI-consent YES (go to renewal). "
            "FORBIDDEN on renewal-check NO (not yet renewed — offer three options). "
            "FORBIDDEN during AI-guide form steps for ordinary Yes/done replies."
        ),
        "speak_during_execution": True,
        "speak_after_execution": False,
        "execution_message_type": "static_text",
        "execution_message_description": _GOODBYE_LINE,
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    }
    if url:
        tool["url"] = url
    return tool


def _finish_video_self_serve_tool() -> Dict[str, Any]:
    """After option-2 video: force goodbye + hang up when user will do it alone."""
    public = _function_base_url()
    url = f"{public}/api/form-filler/retell-function/" if public else ""
    tool: Dict[str, Any] = {
        "type": "custom",
        "name": "finish_video_self_serve",
        "description": (
            "ONLY for option 2 AFTER send_how_to_video_sms already succeeded on "
            "THIS call, when the caller clearly says they will do it themselves / "
            "by myself / on my own / no more help. "
            "FORBIDDEN during option 3 (AI guide), during form fields, on Your "
            "Needs, on the Attention popup, or after they say Yes/No/done/clicked. "
            "Never call this before the how-to video SMS was sent. "
            "Never call this if they want another help option. "
            "Do not invent goodbye text — this tool says "
            "'No problem. Have a good day. Goodbye.' and hangs up."
        ),
        "speak_during_execution": True,
        "speak_after_execution": False,
        "execution_message_type": "static_text",
        "execution_message_description": _GOODBYE_LINE,
        "parameters": {
            "type": "object",
            "properties": {
                "user_reply_text": {
                    "type": "string",
                    "description": (
                        "What the caller just said (e.g. 'I will do it by myself')."
                    ),
                }
            },
            "required": ["user_reply_text"],
        },
    }
    if url:
        tool["url"] = url
    return tool


def _stop_retell_call(call_id: str) -> Tuple[bool, str]:
    call_id = (call_id or "").strip()
    if not call_id:
        return False, "missing call_id"
    # Brief pause so the spoken goodbye can finish before the line drops.
    import time

    time.sleep(2.6)
    status_code, _parsed, err = _retell_request(
        "POST", f"/v2/stop-call/{call_id}"
    )
    if status_code in (200, 204) or status_code < 400:
        logger.info("Retell call stopped call_id=%s", call_id)
        return True, ""
    logger.warning(
        "Retell stop-call failed call_id=%s status=%s err=%s",
        call_id,
        status_code,
        err,
    )
    return False, err or f"HTTP {status_code}"


def _general_tools(flow: str = _FLOW_APPLE_HEALTH) -> List[Dict[str, Any]]:
    del flow  # single Apple Health flow for now
    tools: List[Dict[str, Any]] = [
        _end_call_tool(),
        _transfer_to_live_agent_tool(),
    ]

    public = _function_base_url()
    if not public:
        logger.warning(
            "BACKEND_URL is empty; SMS/hang_up custom tools have no URL."
        )
        return tools

    tools.insert(0, _hang_up_call_tool())
    tools.insert(0, _request_live_agent_transfer_tool())
    tools.insert(0, _send_washington_connection_link_sms_tool())
    # How-to video tools kept in code for handlers/tests but not offered on the agent.
    tools = [_end_call_tool()] + [
        t for t in tools if t.get("name") != "end_call"
    ]
    return tools


def handle_retell_function(
    name: str, args: Dict[str, Any], call: Dict[str, Any]
) -> Dict[str, Any]:
    """Handle Retell custom function calls during the live Apple Health call."""
    tool = (name or "").strip()
    call_id = str((call or {}).get("call_id") or "")
    phone = _phone_for_call(call or {})
    args = args if isinstance(args, dict) else {}
    logger.info(
        "Form filler retell function name=%s call_id=%s phone_last4=%s",
        tool,
        call_id or "-",
        _phone_last4(phone),
    )

    if tool == "request_live_agent_transfer":
        # Mid-call: get-call transcript is empty until the call ends. Retell includes
        # the live transcript on the function webhook `call` object — prefer that.
        import time

        # Prefer the live webhook `call` transcript — get-call is empty mid-call and
        # only slows the handoff when we already heard the user.
        entries = _pick_richest_transcript_entries(call or {})
        detail: Dict[str, Any] = {}
        for _attempt in range(3):
            (
                approved,
                user_text,
                options_ok,
                live_ok,
                consent_offered,
                consent_declined,
            ) = _evaluate_live_agent_transfer_gate(entries)
            if approved:
                break
            if not _live_transfer_gate_needs_retry(entries):
                break
            # Already have a user turn from the webhook — another get-call won't help.
            if _last_user_utterance(entries):
                break
            time.sleep(0.2)
            if call_id:
                detail = _fetch_call_detail(call_id)
                entries = _pick_richest_transcript_entries(call or {}, detail, entries)
        logger.info(
            "Live-agent gate check call_id=%s options_ok=%s live_ok=%s "
            "consent_offered=%s consent_declined=%s users=%s user=%r",
            call_id or "-",
            options_ok,
            live_ok,
            consent_offered,
            consent_declined,
            _transcript_richness(entries)[0],
            (user_text or "")[:120],
        )
        if not approved:
            return {
                "ok": False,
                "approved": False,
                "reason": (
                    "not_ai_consent_decline_or_live_choice"
                    if not options_ok
                    else "not_live_agent_choice"
                ),
                "heard_user": user_text[:160],
                "message": (
                    "REJECTED by server transcript check. Do NOT call "
                    "transfer_to_live_agent. Yes/okay to AI consent only unlocks "
                    "the renewal check — ask if they completed renewal. Transfer is "
                    "allowed only when (1) they declined AI consent, or (2) the "
                    "three options were spoken AND they then chose live agent / "
                    "option 1 / real person. "
                    "If they already clearly said no / don't want to, do NOT ask "
                    "S2u again — call this tool once more then transfer."
                ),
            }
        destination = _destination_phone_from_call(detail, call or {})
        if not destination and call_id:
            detail = _fetch_call_detail(call_id)
            destination = _destination_phone_from_call(detail, call or {})
        unlocked, unlock_err = _unlock_live_transfer(call_id, destination)
        if not unlocked:
            return {
                "ok": False,
                "approved": False,
                "reason": "unlock_failed",
                "message": (
                    "Could not unlock the live-agent transfer "
                    f"({unlock_err or 'unknown'}). Apologize once, re-offer the "
                    "three options, and do NOT claim you are connecting."
                ),
            }
        return {
            "ok": True,
            "approved": True,
            "message": (
                "Approved. IMMEDIATELY call transfer_to_live_agent once NOW — "
                "do not wait, do not re-ask, do not leave silence. "
                "Do not list options again."
            ),
        }

    if tool == "finish_video_self_serve":
        reply = str(args.get("user_reply_text") or "").strip().lower()
        # Hard gate: never hang up unless how-to video SMS was marked for this call.
        # Guide-mode (option 3) previously called this on Attention Yes and dropped
        # the caller mid-form.
        if not call_id or call_id not in _CALL_VIDEO_SENT:
            logger.warning(
                "finish_video_self_serve REJECTED (no video on call) call_id=%s reply=%r",
                call_id or "-",
                reply[:120],
            )
            return {
                "ok": False,
                "ended": False,
                "reason": "video_not_sent",
                "message": (
                    "REJECTED. finish_video_self_serve is ONLY for option 2 after "
                    "the how-to video SMS. Do NOT hang up. Do NOT call end_call. "
                    "Continue guiding the current form step. If this was the "
                    "Attention box, ask: Did you tap Yes or No on the Attention box?"
                ),
            }
        want_other = any(
            m in reply
            for m in (
                "other option",
                "another option",
                "live agent",
                "live person",
                "guide me",
                "option 1",
                "option 3",
                "option one",
                "option three",
            )
        )
        if want_other:
            return {
                "ok": False,
                "ended": False,
                "message": (
                    "They want another option. Do NOT hang up. Re-offer live agent "
                    "or AI guide. Ask which option they prefer."
                ),
            }
        logger.info(
            "finish_video_self_serve hanging up call_id=%s reply=%r",
            call_id or "-",
            reply[:120],
        )
        ok, err = _stop_retell_call(call_id)
        if ok:
            return {
                "ok": True,
                "ended": True,
                "message": "Call ended. Do not speak further.",
            }
        return {
            "ok": False,
            "message": (
                f"Hangup failed ({err or 'unknown'}). Call hang_up_call or end_call now."
            ),
        }

    if tool == "hang_up_call":
        if not call_id:
            return {
                "ok": False,
                "message": (
                    "Missing call_id. Say goodbye once, then call hang_up_call again."
                ),
            }
        ok, err = _stop_retell_call(call_id)
        if ok:
            return {
                "ok": True,
                "ended": True,
                "message": "Call ended. Do not speak further.",
            }
        return {
            "ok": False,
            "message": (
                f"Hangup failed ({err or 'unknown'}). Call end_call now as backup."
            ),
        }

    if tool not in (
        "send_washington_connection_link_sms",
        "send_how_to_video_sms",
    ):
        return {"ok": False, "message": f"Unknown function: {tool or 'missing'}"}

    if not phone:
        return {
            "ok": False,
            "message": (
                "Could not resolve the phone number. Ask them to stay on the line "
                f"and try calling {tool} again. Do NOT hang up."
            ),
        }

    force = bool(args.get("resend"))
    if tool == "send_how_to_video_sms":
        ok, err = _deliver_how_to_video_sms(phone, call_id, force=force)
        success_msg = (
            "The how-to video was texted. Tell them you sent it and to open the text. "
            "Then ask: will you go ahead on your own, or should I try another option? "
            "Do NOT hang up in this turn. On their NEXT reply: if they say "
            "'I will do it' / by myself / no more help, you MUST call "
            "finish_video_self_serve with user_reply_text set to their words. "
            "Do NOT speak goodbye yourself — that tool says goodbye and ends the call. "
            "If they want another option, re-offer live agent or AI guide."
        )
        already_msg = (
            "The how-to video was already texted. Ask them to check their messages. "
            "Then ask if they'll continue on their own or want another option. "
            "When they say 'I will do it' / by myself, MUST call finish_video_self_serve."
        )
        fail_prefix = "Could not text the how-to video"
    else:
        ok, err = _deliver_washington_connection_sms(phone, call_id, force=force)
        success_msg = (
            "Say once: I texted the Washington Connection link to this phone. "
            "Ask them to open the text, tap the link, and say okay when they see "
            "the home page. Then continue guiding. Do not hang up. Do not call "
            "end_call."
        )
        already_msg = (
            "Say once: The Washington Connection link was already texted to this "
            "phone. Ask them to open that text, tap the link, and say okay when "
            "they see the home page. Do not hang up. Do not call end_call."
        )
        fail_prefix = "Could not text the Washington Connection link"

    if ok:
        if call_id and tool == "send_how_to_video_sms":
            _CALL_VIDEO_SENT.add(call_id)
            try:
                from form_filler.call_reporting import mark_video_sms

                mark_video_sms(call_id)
            except Exception:
                logger.exception("Call report video mark failed call_id=%s", call_id)
        if call_id and tool == "send_washington_connection_link_sms":
            try:
                from form_filler.call_reporting import mark_wc_link_sms

                mark_wc_link_sms(call_id)
            except Exception:
                logger.exception("Call report WC link mark failed call_id=%s", call_id)
        if call_id and err != "already sent":
            _CALL_SMS_COUNTS[call_id] = _CALL_SMS_COUNTS.get(call_id, 0) + 1
        if err == "already sent":
            return {
                "ok": True,
                "saved": True,
                "link_sent": True,
                "message": already_msg,
            }
        return {
            "ok": True,
            "saved": True,
            "link_sent": True,
            "message": success_msg,
        }

    logger.warning(
        "Form filler SMS tool failed tool=%s call_id=%s err=%s",
        tool,
        call_id or "-",
        err or "unknown",
    )
    return {
        "ok": False,
        "link_sent": False,
        "message": (
            f"{fail_prefix}. Say sorry once, then call {tool} one more time "
            "with resend true if needed. Do not say a team will send it. "
            "Do not hang up."
        ),
    }


def map_retell_call_status(raw: str) -> str:
    """Map Retell call_status to a short UI label."""
    key = (raw or "").strip().lower()
    if key in ("ended", "analyzed", "done", "completed"):
        return "Completed"
    if key in ("error", "failed", "not_connected"):
        return "Failed"
    if key in ("registered", "ongoing", "in_progress", "connecting"):
        return "In progress"
    if not key:
        return "In progress"
    return raw.strip().replace("_", " ").title()


def get_form_filler_call_status(call_id: str) -> Dict[str, Any]:
    """Fetch live Retell status for a call shown in the UI call log."""
    call_id = (call_id or "").strip()
    if not call_id:
        return {"ok": False, "error": "Missing call_id.", "status_code": 400}
    detail = _fetch_call_detail(call_id)
    if not detail:
        return {
            "ok": False,
            "error": "Call not found.",
            "status_code": 404,
            "call_id": call_id,
        }
    raw = str(
        detail.get("call_status") or detail.get("status") or ""
    ).strip()
    disconnection = str(detail.get("disconnection_reason") or "")
    mapped = map_retell_call_status(raw)
    try:
        from form_filler.call_reporting import upsert_from_retell_call

        upsert_from_retell_call(detail)
    except Exception:
        logger.exception("Call report upsert from status failed call_id=%s", call_id)
    # Backup if Retell webhook was missing/down: staff UI poll can still trigger SMS.
    if mapped in ("Completed", "Failed") and disconnection:
        try:
            from form_filler.outreach_sms import maybe_send_call_outreach_sms

            maybe_send_call_outreach_sms(detail)
        except Exception:
            logger.exception(
                "Outreach SMS from call-status failed call_id=%s", call_id
            )
    return {
        "ok": True,
        "call_id": call_id,
        "retell_status": raw,
        "status": mapped,
        "disconnection_reason": disconnection,
    }


def handle_retell_webhook(payload: Dict[str, Any]) -> None:
    """Retell webhook — mid-call tools still send SMS; missed/mid-call follow-ups fire here."""
    event = str(payload.get("event") or "")
    call = payload.get("call") if isinstance(payload.get("call"), dict) else {}
    if not call:
        return
    logger.info(
        "Form filler webhook event=%s call_id=%s reason=%s status=%s",
        event,
        call.get("call_id"),
        call.get("disconnection_reason"),
        call.get("call_status") or call.get("status"),
    )
    if event in ("call_started", "call_ended", "call_analyzed"):
        try:
            from form_filler.call_reporting import upsert_from_retell_call

            upsert_from_retell_call(call)
        except Exception:
            logger.exception(
                "Call report upsert failed call_id=%s", call.get("call_id")
            )
    # call_ended / call_analyzed: missed or mid-call follow-up SMS (deduped).
    if event in ("call_ended", "call_analyzed"):
        try:
            from form_filler.outreach_sms import maybe_send_call_outreach_sms

            result = maybe_send_call_outreach_sms(call)
            logger.info(
                "Outreach SMS result call_id=%s result=%s",
                call.get("call_id"),
                result,
            )
        except Exception:
            logger.exception(
                "Outreach SMS failed call_id=%s", call.get("call_id")
            )


def _agent_call_settings(flow: str = _FLOW_APPLE_HEALTH) -> Dict[str, Any]:
    org = _organization_name()
    return {
        "language": "multi",
        # First-turn only; keep short so pickup feels immediate.
        "begin_message_delay_ms": 200,
        # 1 = no added wait after caller stops (Response Wait = 0).
        "responsiveness": 1,
        # Off: form guide has long typing silence then short "done" —
        # dynamic wait learns to respond slower and adds 1–3s after done.
        "enable_dynamic_responsiveness": False,
        "interruption_sensitivity": 0.8,
        # Prefer speed over accuracy for short cues like "done" / "next".
        "stt_mode": "fast",
        "call_screening_option": {
            "agent_identity": "Maya",
            "call_purpose": (
                f"calling from {org} about the Washington Apple Health application"
            ),
        },
        "voicemail_option": {
            "detection_prompt": (
                "Treat only a classic answering-machine or carrier voicemail "
                "greeting as voicemail. Do not treat iPhone Silence Unknown "
                "Callers, Siri or Google call screening, or a live person "
                "as voicemail."
            ),
            "action": {
                "type": "static_text",
                "text": (
                    f"Hi, this is Maya, an AI assistant calling from {org} "
                    "about your Apple Health application. Please call "
                    "{{callback_number}} when you have a moment."
                ),
            },
        },
    }


def _create_llm(
    name: str, prompt: str, greeting: str, *, flow: str = _FLOW_APPLE_HEALTH
) -> Tuple[str, str]:
    payload = {
        "model": (getattr(settings, "RETELL_MODEL", "") or "").strip() or None,
        # Dedicated capacity — lowers / steadies LLM latency after short cues.
        "model_high_priority": True,
        "general_prompt": prompt,
        "begin_message": greeting,
        "start_speaker": "agent",
        "general_tools": _general_tools(flow),
    }
    payload = {k: v for k, v in payload.items() if v is not None}
    status_code, parsed, err = _retell_request(
        "POST", "/create-retell-llm", json_body=payload
    )
    if status_code >= 400:
        return "", err or "Failed to create Retell LLM."
    data = parsed if isinstance(parsed, dict) else {}
    llm_id = str(data.get("llm_id") or data.get("id") or "").strip()
    if not llm_id:
        return "", "Retell LLM create response missing llm_id."
    logger.info("Retell LLM created name=%s llm_id=%s flow=%s", name, llm_id, flow)
    return llm_id, ""


def _update_llm(
    llm_id: str, prompt: str, greeting: str, *, flow: str = _FLOW_APPLE_HEALTH
) -> Tuple[bool, str]:
    payload: Dict[str, Any] = {
        "general_prompt": prompt,
        "begin_message": greeting,
        "start_speaker": "agent",
        "general_tools": _general_tools(flow),
        # Dedicated capacity — lowers / steadies LLM latency after short cues.
        "model_high_priority": True,
    }
    model = (getattr(settings, "RETELL_MODEL", "") or "").strip()
    if model:
        payload["model"] = model
    status_code, _parsed, err = _retell_request(
        "PATCH", f"/update-retell-llm/{llm_id}", json_body=payload
    )
    if status_code >= 400:
        return False, err or "Failed to update Retell LLM."
    logger.info("Retell LLM updated llm_id=%s flow=%s", llm_id, flow)
    return True, ""


def _publish_agent_version(agent_id: str, version: Any = 0) -> Tuple[bool, str]:
    if not agent_id:
        return False, "missing agent_id"
    try:
        ver = int(version) if version is not None else 0
    except (TypeError, ValueError):
        ver = 0
    status_code, _parsed, err = _retell_request(
        "POST",
        f"/publish-agent-version/{agent_id}",
        json_body={
            "version": ver,
            "version_description": "form_filler sync",
        },
    )
    if status_code >= 400:
        logger.warning(
            "Retell publish failed agent=%s version=%s err=%s",
            agent_id,
            ver,
            err,
        )
        return False, err or f"HTTP {status_code}"
    logger.info("Retell agent published agent=%s version=%s", agent_id, ver)
    return True, ""


def _agent_payload(name: str, llm_id: str, *, flow: str = _FLOW_APPLE_HEALTH) -> Dict[str, Any]:
    voice = (getattr(settings, "RETELL_VOICE", "") or "").strip() or "retell-Cimo"
    payload: Dict[str, Any] = {
        "agent_name": name,
        "response_engine": {"type": "retell-llm", "llm_id": llm_id},
        "voice_id": voice,
        "language": "multi",
        "max_call_duration_ms": max(1, APPLE_HEALTH_MAX_DURATION_MINUTES) * 60 * 1000,
        "data_storage_setting": "everything",
        **_agent_call_settings(flow),
    }
    webhook = _retell_webhook_url()
    if webhook:
        payload["webhook_url"] = webhook
        payload["webhook_events"] = ["call_started", "call_ended", "call_analyzed"]
    return payload


def _create_agent(
    name: str, llm_id: str, *, flow: str = _FLOW_APPLE_HEALTH
) -> Tuple[str, str]:
    payload = _agent_payload(name, llm_id, flow=flow)
    status_code, parsed, err = _retell_request(
        "POST", "/create-agent", json_body=payload
    )
    if status_code >= 400:
        return "", err or "Failed to create Retell agent."
    data = parsed if isinstance(parsed, dict) else {}
    agent_id = _agent_id_of(data)
    if not agent_id:
        return "", "Retell agent create response missing agent_id."
    _publish_agent_version(agent_id, data.get("version"))
    logger.info("Retell agent created name=%s agent_id=%s flow=%s", name, agent_id, flow)
    return agent_id, ""


def _create_agent_version(agent_id: str, base_version: Any) -> Tuple[Any, Dict[str, Any], str]:
    """Create a new draft version of an existing agent (same agent_id)."""
    try:
        base = int(base_version) if base_version is not None else 0
    except (TypeError, ValueError):
        base = 0
    status_code, parsed, err = _retell_request(
        "POST",
        f"/create-agent-version/{agent_id}",
        json_body={"base_version": base},
    )
    if status_code >= 400 or not isinstance(parsed, dict):
        return None, {}, err or "Failed to create agent draft version."
    return parsed.get("version"), parsed, ""


def _update_agent(
    agent_id: str,
    name: str,
    llm_id: str,
    *,
    flow: str = _FLOW_APPLE_HEALTH,
    version: Any = None,
    publish: bool = True,
) -> Tuple[bool, str, Any]:
    """Update an agent draft (optionally a specific version) and publish it."""
    payload = _agent_payload(name, llm_id, flow=flow)
    params = None
    if version is not None:
        try:
            params = {"version": int(version)}
        except (TypeError, ValueError):
            params = {"version": version}
    status_code, parsed, err = _retell_request(
        "PATCH",
        f"/update-agent/{agent_id}",
        json_body=payload,
        params=params,
    )
    if status_code >= 400:
        return False, err or "Failed to update Retell agent.", None
    data = parsed if isinstance(parsed, dict) else {}
    draft_version = data.get("version", version)
    if publish:
        ok, pub_err = _publish_agent_version(agent_id, draft_version)
        if not ok:
            return False, pub_err or "Failed to publish updated agent.", draft_version
    logger.info(
        "Retell agent updated agent_id=%s name=%s version=%s published=%s flow=%s",
        agent_id,
        name,
        draft_version,
        publish,
        flow,
    )
    return True, "", draft_version


def _ensure_agent(configured_id: str, *, flow: str = _FLOW_APPLE_HEALTH) -> Tuple[str, str]:
    """Resolve the pinned Apple Health Retell agent. Never creates a new agent."""
    del flow  # kept for call-site compatibility
    configured_id = (configured_id or "").strip()
    if configured_id:
        status_code, parsed, err = _retell_request(
            "GET", f"/get-agent/{configured_id}"
        )
        if status_code < 400 and isinstance(parsed, dict) and _agent_id_of(parsed):
            agent_id = _agent_id_of(parsed)
            logger.info(
                "Using pinned Retell agent id=%s name=%s published=%s ver=%s",
                agent_id,
                parsed.get("agent_name"),
                parsed.get("is_published"),
                parsed.get("version"),
            )
            return agent_id, ""
        return "", err or (
            f"Pinned Retell agent {configured_id} was not found. "
            "Fix FORM_FILLER_APPLE_HEALTH_AGENT_ID."
        )

    return "", (
        "FORM_FILLER_APPLE_HEALTH_AGENT_ID is missing. "
        "Run: python manage.py sync_apple_health_retell_agent"
    )


def place_form_filler_call(
    *,
    phone_number: str,
    name: str = "",
    date_of_birth: str = "",
    live_agent_name: str = "",
    live_agent_phone: str = "",
    live_agent_title: str = "",
    live_agent_hours: str = "",
) -> Dict[str, Any]:
    """Place an outbound Apple Health guide call through Retell AI."""
    if not _api_key():
        return {
            "ok": False,
            "error": "Retell AI is not configured. Set RETELL_API_KEY.",
            "status_code": 503,
        }

    phone = normalize_phone(phone_number)
    if not phone or len(_digits(phone)) < 10:
        return {"ok": False, "error": "Invalid phone_number.", "status_code": 400}

    dob = (date_of_birth or "").strip()
    if not dob:
        return {
            "ok": False,
            "error": "Date of birth is required.",
            "status_code": 400,
        }

    agent_phone = normalize_phone(live_agent_phone) or _live_agent_phone_fallback()
    agent_name = (live_agent_name or "").strip() or _live_agent_name_fallback()
    if not agent_phone or len(_digits(agent_phone)) < 10:
        return {
            "ok": False,
            "error": "Please add a live agent phone before starting the call.",
            "status_code": 400,
        }
    if not agent_name:
        return {
            "ok": False,
            "error": "Please add a live agent name before starting the call.",
            "status_code": 400,
        }

    from_number, from_err = _resolve_from_number()
    if not from_number:
        return {"ok": False, "error": from_err, "status_code": 503}

    # Outbound calls MUST reuse the pinned agent. Never create LLM/agent here.
    configured_id = (
        _dotenv_get("FORM_FILLER_APPLE_HEALTH_AGENT_ID")
        or getattr(settings, "FORM_FILLER_APPLE_HEALTH_AGENT_ID", "")
        or ""
    ).strip()
    if not configured_id:
        return {
            "ok": False,
            "error": (
                "FORM_FILLER_APPLE_HEALTH_AGENT_ID is missing. "
                "Run: python manage.py sync_apple_health_retell_agent"
            ),
            "status_code": 503,
        }

    resolved_agent, agent_err = _ensure_agent(configured_id)
    if not resolved_agent:
        return {"ok": False, "error": agent_err, "status_code": 502}

    region = detect_region(phone)
    if region == "in":
        _allow_india_outbound(from_number)

    who = (name or "").strip() or "there"
    agent_title = (live_agent_title or "").strip()
    agent_hours = (live_agent_hours or "").strip()
    # Prefer Retell's latest published build of this same agent_id (no new agent).
    payload: Dict[str, Any] = {
        "from_number": from_number,
        "to_number": phone,
        "override_agent_id": resolved_agent,
        "override_agent_version": "latest_published",
        "retell_llm_dynamic_variables": {
            "name": who,
            "first_name": who,
            "patient_name": who,
            "date_of_birth": dob,
            "organization_name": _organization_name(),
            "form_name": "Apple Health",
            "phone": phone,
            "partner_link": _washington_connection_link(),
            "how_to_video_link": _how_to_video_link(),
            "live_agent_name": agent_name,
            "live_agent_phone": agent_phone,
            # Locked until request_live_agent_transfer verifies transcript + unlocks.
            _TRANSFER_UNLOCK_VAR: "",
            "live_agent_title": agent_title,
            "live_agent_hours": agent_hours,
            "callback_number": "1-877-501-2233",
        },
        "metadata": {
            "source": "form_filler_retell",
            "flow": _FLOW_APPLE_HEALTH,
            "agent_id": resolved_agent,
            "live_agent_phone": agent_phone,
            "live_agent_name": agent_name,
            "date_of_birth": dob,
        },
    }

    status_code, parsed, err = _retell_request(
        "POST", "/v2/create-phone-call", json_body=payload
    )
    if status_code >= 400:
        return {
            "ok": False,
            "error": err or "Failed to place Retell call.",
            "status_code": status_code if status_code != 502 else 502,
        }

    data = parsed if isinstance(parsed, dict) else {}
    call_id = str(data.get("call_id") or data.get("id") or "").strip()
    if not call_id:
        return {
            "ok": False,
            "error": "Retell response missing call_id.",
            "status_code": 502,
        }

    logger.info(
        "Apple Health call placed agent=%s call_id=%s",
        resolved_agent,
        call_id,
    )
    _CALL_PHONES[call_id] = phone
    _CALL_SMS_COUNTS.setdefault(call_id, 0)
    _CALL_TRANSFER_UNLOCKED.discard(call_id)
    try:
        from form_filler.call_reporting import upsert_call_record

        upsert_call_record(
            call_id=call_id,
            patient_name=who if who != "there" else "",
            phone=phone,
            status=str(data.get("call_status") or data.get("status") or "registered"),
            live_agent_name=agent_name,
            direction="outbound",
        )
    except Exception:
        logger.exception("Call report create failed call_id=%s", call_id)
    return {
        "ok": True,
        "call_id": call_id,
        "status": data.get("call_status") or data.get("status") or "registered",
        "region": region,
        "from_number": from_number,
        "phone_last4": _phone_last4(phone),
        "agent_id": resolved_agent,
        "provider": "retell",
        "flow": _FLOW_APPLE_HEALTH,
        "form_name": "Apple Health",
        "message": "Apple Health Guide call placed through Retell AI.",
    }
