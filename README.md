# WT_AI_Guide

Standalone Washington Apple Health voice guide.

Staff/backend places an outbound **Retell AI** call. Maya guides the patient while they fill Apple Health on [Washington Connection](https://www.washingtonconnection.org/home/home.go?locale=en_US).

This project does **not** include GridSocial modules such as `payor`, `chat`, `gamebuilder`, `agent`, `user`, etc. Those are not required.

## Layout

```
WT_AI_Guide/
  config/           Django settings + URLs
  form_filler/      Retell outbound + Maya prompt + SMS tool
  common/           Minimal API response helpers
  validators/       Error constants used by the API
  manage.py
  requirements.txt
```

## Setup

```bash
cd E:\Murali\WT_AI_Guide
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# edit .env with Retell + Twilio + BACKEND_URL
```

## Run

```bash
python manage.py runserver 8000
```

Health: `GET /`  
Outbound: `POST /api/form-filler/outbound/`

```json
{
  "phone_number": "+1XXXXXXXXXX",
  "name": "Patient Name"
}
```

## Sync Maya prompt to Retell

After editing `form_filler/apple_health_prompt.py`:

```bash
python manage.py sync_apple_health_retell_agent
```

## Required env

| Key | Purpose |
|---|---|
| `RETELL_API_KEY` | Retell API |
| `FORM_FILLER_FROM_NUMBER` / `RETELL_FROM_NUMBER` | Caller ID |
| `FORM_FILLER_APPLE_HEALTH_AGENT_ID` | Pinned Maya agent |
| `BACKEND_URL` | Public HTTPS base so Retell can call `/api/form-filler/retell-function/` |
| `TWILIO_*` | SMS for Washington Connection link |
