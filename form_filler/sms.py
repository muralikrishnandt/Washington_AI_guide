# -*- coding: utf-8 -*-
"""Minimal Twilio SMS helper for Washington Connection link texts."""

from __future__ import annotations

import logging
from typing import Tuple

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

_TWILIO_API = "https://api.twilio.com/2010-04-01"
_SMS_LIMIT = 1500


def send_twilio_sms(to_number: str, body: str, from_number: str = "") -> Tuple[str, str]:
    sid = (getattr(settings, "TWILIO_ACCOUNT_SID", "") or "").strip().strip("'\"")
    token = (getattr(settings, "TWILIO_AUTH_TOKEN", "") or "").strip().strip("'\"")
    default_from = (getattr(settings, "TWILIO_PHONE_NUMBER", "") or "").strip().strip("'\"")
    if not sid or not token:
        return "", "Twilio is not configured. Set TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN."
    from_number = (from_number or default_from).strip()
    if not from_number:
        return "", "Twilio from-number missing. Set TWILIO_PHONE_NUMBER."
    text = (body or "").strip()
    if not text:
        return "", "SMS body is empty."

    message_sid = ""
    chunks = [text[i : i + _SMS_LIMIT] for i in range(0, len(text), _SMS_LIMIT)]
    for chunk in chunks:
        response = requests.post(
            f"{_TWILIO_API}/Accounts/{sid}/Messages.json",
            auth=(sid, token),
            data={"To": to_number, "From": from_number, "Body": chunk},
            timeout=25,
        )
        try:
            payload = response.json()
        except Exception:
            payload = {}
        if response.status_code >= 400:
            err = str(
                payload.get("message") or payload.get("error_message") or response.text
            )[:400]
            logger.warning("Twilio SMS failed status=%s err=%s", response.status_code, err)
            return message_sid, err or "Twilio rejected the SMS."
        message_sid = str(payload.get("sid") or message_sid)
    return message_sid, ""
