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

# Phrases that only mean "timing is fine" — never live-agent intent.
_GOOD_TIME_YES_PHRASES = frozenset(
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
        "we can proceed",
        "we can proceed now",
        "yes we can proceed",
        "yes we can proceed now",
        "yes we can",
        "yeah we can proceed",
        "continue",
        "ready",
        "now is good",
        "good time",
        "it's a good time",
        "it is a good time",
        "yes please",
        "okay proceed",
        "sure proceed",
    }
)
_LIVE_AGENT_MARKERS = (
    "live agent",
    "live person",
    "real person",
    "human agent",
    "human please",
    "transfer me",
    "talk to someone",
    "talk to a person",
    "speak to someone",
    "option 1",
    "option one",
    "number 1",
    "number one",
    "connect me",
    "live help",
)
_OPTIONS_OFFERED_MARKERS = (
    "four ways",
    "four help",
    "how-to video",
    "howto video",
    "text you a how-to",
    "which option do you prefer",
    "which option",
    "live agent who can",
    "guide you live",
    "fill the form for you",
    "option one",
    "one — connect",
    "two — text",
    "three — i can guide",
    "four — i can collect",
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
            "CRITICAL: Do NOT call this tool automatically. First ASK whether they "
            "already have the link or want it by text message, then WAIT for their "
            "answer. Call this tool ONLY when they clearly say they do not have the "
            "link / want you to text it / need a resend because the text did not "
            "arrive. If they already have the link, do NOT call this — tell them to "
            "open it. Never call this in the same turn as the opening intro or the "
            "link question. On success: say you texted it and help them open the "
            "home page. Do not hang up. Do not call end_call while texting."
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
    return []


def _last_user_utterance(entries: List[Dict[str, Any]]) -> str:
    for entry in reversed(entries):
        if str(entry.get("role") or "") == "user":
            return str(entry.get("content") or "").strip()
    return ""


def _agent_utterances_before_last_user(entries: List[Dict[str, Any]]) -> List[str]:
    last_user_idx = -1
    for idx in range(len(entries) - 1, -1, -1):
        if str(entries[idx].get("role") or "") == "user":
            last_user_idx = idx
            break
    if last_user_idx < 0:
        return []
    return [
        str(e.get("content") or "").strip()
        for e in entries[:last_user_idx]
        if str(e.get("role") or "") == "agent" and str(e.get("content") or "").strip()
    ]


def _options_were_offered(agent_texts: List[str]) -> bool:
    joined = _normalize_utterance(" ".join(agent_texts))
    if not joined:
        return False
    hits = sum(1 for marker in _OPTIONS_OFFERED_MARKERS if marker in joined)
    has_menu = (
        ("live agent" in joined or "live person" in joined)
        and ("video" in joined)
        and ("guide" in joined or "fill" in joined)
        and ("option" in joined or "four" in joined or "ways" in joined)
    )
    return has_menu or hits >= 3


def _is_live_agent_choice(user_text: str) -> bool:
    compact = _normalize_utterance(user_text)
    if not compact:
        return False
    if compact in _GOOD_TIME_YES_PHRASES:
        return False
    # Timing-only proceed/yes variants that still contain no live markers.
    timing_hints = (
        "proceed",
        "good time",
        "go ahead",
        "continue",
        "we can",
        "ready",
    )
    if any(h in compact for h in timing_hints) and not any(
        m in compact for m in _LIVE_AGENT_MARKERS
    ):
        # Bare "yes"/"okay" already covered; longer timing replies stay blocked.
        if not any(
            m in compact
            for m in (
                "option 1",
                "option one",
                "number 1",
                "number one",
                "live",
                "agent",
                "human",
                "transfer",
                "person",
            )
        ):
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
    }:
        return True
    return any(marker in compact for marker in _LIVE_AGENT_MARKERS)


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


def _request_live_agent_transfer_tool() -> Dict[str, Any]:
    """Server-side gate — verifies transcript, then unlocks transfer destination."""
    public = _function_base_url()
    url = f"{public}/api/form-filler/retell-function/" if public else ""
    tool: Dict[str, Any] = {
        "type": "custom",
        "name": "request_live_agent_transfer",
        "description": (
            "Required BEFORE transfer_to_live_agent. Call ONLY after you already "
            "listed the four help options AND the caller then clearly chose live "
            "agent / option 1 / real person. "
            "NEVER call this after a yes / okay / sure / proceed to "
            "'Is now a good time?' — that is timing only; speak the four options. "
            "The server verifies the real transcript (not your arguments). "
            "If ok=false: do NOT transfer; list the four options. "
            "If ok=true: immediately call transfer_to_live_agent once."
        ),
        "speak_during_execution": False,
        "speak_after_execution": True,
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
            "NEVER call this after 'Is now a good time?' (yes/okay/proceed). "
            "NEVER say the live agent's personal name. "
            "Do not invent a connecting line; request_live_agent_transfer already "
            "handled that when approved. If this fails, speak the four options — "
            "do NOT claim you are connecting."
        ),
        "transfer_destination": {
            "type": "predefined",
            "number": "{{" + _TRANSFER_UNLOCK_VAR + "}}",
        },
        "transfer_option": {
            "type": "cold_transfer",
            "show_transferee_as_caller": False,
        },
        # Silent — avoids "connecting…" when the LLM bypasses the gate and transfer fails.
        "speak_during_execution": False,
    }


_GOODBYE_LINE = "No problem. Have a good day. Goodbye."


def _end_call_tool() -> Dict[str, Any]:
    return {
        "type": "end_call",
        "name": "end_call",
        "description": (
            "End the phone call now. Use after a CLEAR not-a-good-time "
            "(busy / call later / not now / confirmed bad time), wrong person handled, "
            "or final goodbye. "
            "For option-2 self-serve after the how-to video, prefer "
            "finish_video_self_serve instead of this tool. "
            "Do NOT call this for soft yeses to 'Is now a good time?' such as mm, "
            "mm-hmm, uh-huh, mm yes, okay, sure, proceed — those mean continue. "
            "Do NOT call this on a bare 'no' the first time after the good-time "
            "question — confirm once first. "
            "IMPORTANT: Do not speak a separate goodbye message — call this tool "
            "and it will say exactly: 'No problem. Have a good day. Goodbye.' "
            "Never call while an SMS is sending or while transferring. Never call "
            "right after sending the video BEFORE asking if they will continue "
            "on their own."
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
            "Force hang up if end_call did not run. Use for not-a-good-time or "
            "final goodbye. For option-2 self-serve after the video, prefer "
            "finish_video_self_serve instead. Do not speak your own goodbye — "
            "this tool says 'No problem. Have a good day. Goodbye.' then ends "
            "the call. Never call while texting or transferring."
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
            "REQUIRED after the how-to video when the caller says they will do it "
            "themselves / by myself / I will do it / on my own / no more help / "
            "I'm good. Call this tool INSTEAD of speaking. Do not invent goodbye "
            "text. This tool says exactly 'No problem. Have a good day. Goodbye.' "
            "and hangs up the call. Never call this before the video SMS was sent. "
            "Never call this if they want another help option."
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
    tools.insert(0, _finish_video_self_serve_tool())
    tools.insert(0, _request_live_agent_transfer_tool())
    tools.insert(0, _send_how_to_video_sms_tool())
    tools.insert(0, _send_washington_connection_link_sms_tool())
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
        # Trust the live Retell transcript — never LLM-supplied choice flags/text.
        detail = _fetch_call_detail(call_id) if call_id else {}
        entries = _transcript_entries(detail)
        user_text = _last_user_utterance(entries)
        agent_before = _agent_utterances_before_last_user(entries)
        options_ok = _options_were_offered(agent_before)
        live_ok = _is_live_agent_choice(user_text)
        logger.info(
            "Live-agent gate check call_id=%s options_ok=%s live_ok=%s user=%r",
            call_id or "-",
            options_ok,
            live_ok,
            (user_text or "")[:120],
        )
        if not (options_ok and live_ok):
            return {
                "ok": False,
                "approved": False,
                "reason": (
                    "options_not_offered"
                    if not options_ok
                    else "not_live_agent_choice"
                ),
                "heard_user": user_text[:160],
                "message": (
                    "REJECTED by server transcript check. Do NOT call "
                    "transfer_to_live_agent. A yes/okay/sure/proceed to "
                    "'Is now a good time?' is ONLY a timing yes — speak the four "
                    "help options and ask which option they prefer. Transfer is "
                    "allowed only after those options were spoken AND the caller "
                    "then clearly chose live agent / option 1 / real person."
                ),
            }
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
                    "four options, and do NOT claim you are connecting."
                ),
            }
        return {
            "ok": True,
            "approved": True,
            "message": (
                "Approved. Say once: Okay — I will connect you with the live agent "
                "now. Please stay on the line. Then IMMEDIATELY call "
                "transfer_to_live_agent once. Do not list options again."
            ),
        }

    if tool == "finish_video_self_serve":
        reply = str(args.get("user_reply_text") or "").strip().lower()
        if call_id and call_id not in _CALL_VIDEO_SENT:
            # Prefer video first, but never leave the caller stuck: still hang up
            # when they clearly chose self-serve after option 2.
            logger.warning(
                "finish_video_self_serve without prior video mark call_id=%s",
                call_id,
            )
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
                "option 4",
                "option one",
                "option three",
                "option four",
            )
        )
        if want_other:
            return {
                "ok": False,
                "ended": False,
                "message": (
                    "They want another option. Do NOT hang up. Re-offer live agent, "
                    "AI guide, and AI fill. Ask which option they prefer."
                ),
            }
        logger.info(
            "finish_video_self_serve hanging up call_id=%s reply=%r",
            call_id or "-",
            reply[:120],
        )
        if not call_id:
            return {
                "ok": False,
                "message": "Missing call_id. Call finish_video_self_serve again.",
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
            "If they want another option, re-offer live agent / AI guide / AI fill."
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


def handle_retell_webhook(payload: Dict[str, Any]) -> None:
    """Retell webhook — SMS is sent only via the custom tool."""
    event = str(payload.get("event") or "")
    call = payload.get("call") if isinstance(payload.get("call"), dict) else {}
    if not call:
        return
    logger.debug(
        "Form filler webhook event=%s call_id=%s",
        event,
        call.get("call_id"),
    )


def _agent_call_settings(flow: str = _FLOW_APPLE_HEALTH) -> Dict[str, Any]:
    org = _organization_name()
    return {
        "language": "multi",
        "begin_message_delay_ms": 800,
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
    return {
        "agent_name": name,
        "response_engine": {"type": "retell-llm", "llm_id": llm_id},
        "voice_id": voice,
        "language": "multi",
        "max_call_duration_ms": max(1, APPLE_HEALTH_MAX_DURATION_MINUTES) * 60 * 1000,
        "data_storage_setting": "everything",
        **_agent_call_settings(flow),
    }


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
