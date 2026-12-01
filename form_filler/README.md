# Form filler — Apple Health guide (staff API)

Staff/backend places an outbound Retell AI call. Maya guides the patient while they fill Apple Health on Washington Connection. No patient self-service UI.

## Request fields (only these)

| Field | Required | Notes |
|---|---|---|
| `phone_number` | yes | Patient phone (E.164 or 10-digit US) |
| `name` | no | Used in Maya greeting / prompt variables |

```http
POST /api/form-filler/outbound/
Content-Type: application/json

{
  "phone_number": "+1XXXXXXXXXX",
  "name": "Patient Name"
}
```

Success `result` fields: `call_id`, `status`, `flow` (`apple_health`), `message`.

## Required env

- `RETELL_API_KEY`
- `FORM_FILLER_FROM_NUMBER` or `RETELL_FROM_NUMBER`
- `FORM_FILLER_APPLE_HEALTH_AGENT_ID`
- `FORM_FILLER_ORG_NAME`
- `DEFAULT_COUNTRY_CODE` (usually `+1`)
- `BACKEND_URL` — public HTTPS base for `/api/form-filler/retell-function/`
- `FORM_FILLER_WEBHOOK_URL` — `{BACKEND_URL}/api/form-filler/retell-webhook/`
- `FORM_FILLER_HOW_TO_VIDEO_LINK` — option 2 SMS video URL
- `LIVE_AGENT_*` — optional fallbacks only; prefer the **Live agent** UI screen

## Call help options

1. Live person — Retell `transfer_to_live_agent` uses `{{live_agent_phone}}` from the Live agent UI (sent on outbound)
2. How-to video — custom tool texts `FORM_FILLER_HOW_TO_VIDEO_LINK`
3. AI guide — existing Maya screen-by-screen guide
4. AI fill — stubbed for next module

## Sync Maya prompt to Retell

```bash
python manage.py sync_apple_health_retell_agent
```

## Other endpoints

- `POST /api/form-filler/retell-function/` — SMS tool callback
- `POST /api/form-filler/retell-webhook/` — call events
