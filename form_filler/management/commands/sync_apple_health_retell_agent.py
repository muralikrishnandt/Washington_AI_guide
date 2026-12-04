# -*- coding: utf-8 -*-
"""Push the local Apple Health Maya prompt/tools to a Retell agent.

Reuse the pinned agent whenever possible:
1. If FORM_FILLER_APPLE_HEALTH_AGENT_ID exists → update its LLM + agent, publish
2. Else → create LLM + agent once, pin the agent id into .env

Outbound calls never create agents; they only reuse this pin.
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from form_filler.apple_health_prompt import (
    APPLE_HEALTH_AGENT_NAME,
    APPLE_HEALTH_LLM_NAME,
    apple_health_greeting,
    apple_health_prompt,
)
from form_filler.retell_services import (
    _FLOW_APPLE_HEALTH,
    _agent_call_settings,
    _api_key,
    _create_agent,
    _create_agent_version,
    _create_llm,
    _dotenv_get,
    _llm_id_of,
    _publish_agent_version,
    _retell_request,
    _retell_webhook_url,
    _update_llm,
)


def _update_env_agent_id(agent_id: str) -> Path:
    env_path = Path(settings.BASE_DIR) / ".env"
    key = "FORM_FILLER_APPLE_HEALTH_AGENT_ID"
    line = f"{key}={agent_id}"
    if not env_path.exists():
        env_path.write_text(line + "\n", encoding="utf-8")
        return env_path

    text = env_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    found = False
    for i, raw in enumerate(lines):
        if raw.strip().startswith(f"{key}="):
            lines[i] = line
            found = True
            break
    if not found:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append(line)
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return env_path


class Command(BaseCommand):
    help = (
        "Sync apple_health_prompt.py onto the pinned Retell agent "
        "(update in place). Creates the agent only if none is pinned."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Print planned actions without creating/updating Retell resources.",
        )
        parser.add_argument(
            "--force-new",
            action="store_true",
            help="Always create a brand-new LLM+agent and re-pin .env (legacy).",
        )
        parser.add_argument(
            "--skip-env-write",
            action="store_true",
            help="Do not update .env with the agent id.",
        )

    def handle(self, *args, **options):
        if not _api_key():
            raise CommandError("RETELL_API_KEY is not configured.")

        current = (
            _dotenv_get("FORM_FILLER_APPLE_HEALTH_AGENT_ID")
            or getattr(settings, "FORM_FILLER_APPLE_HEALTH_AGENT_ID", "")
            or ""
        ).strip()
        prompt = apple_health_prompt()
        greeting = apple_health_greeting()
        force_new = bool(options.get("force_new"))

        self.stdout.write(
            f"Current pinned agent={current or '(none)'} "
            f"agent_name={APPLE_HEALTH_AGENT_NAME!r} "
            f"prompt_chars={len(prompt)} "
            f"mode={'force-new' if force_new else 'reuse-or-create-once'}"
        )

        if options.get("dry_run"):
            if current and not force_new:
                self.stdout.write(
                    self.style.WARNING(
                        f"Dry run — would UPDATE existing agent {current} "
                        "(LLM prompt/tools + publish)."
                    )
                )
            else:
                self.stdout.write(
                    self.style.WARNING(
                        "Dry run — would CREATE a new LLM + agent, publish, "
                        "and pin FORM_FILLER_APPLE_HEALTH_AGENT_ID."
                    )
                )
            return

        # Preferred path: reuse pinned agent_id via draft version → update → publish.
        if current and not force_new:
            st, agent_body, get_err = _retell_request("GET", f"/get-agent/{current}")
            if st >= 400 or not isinstance(agent_body, dict):
                raise CommandError(
                    get_err
                    or f"Pinned agent {current} not found. "
                    "Fix FORM_FILLER_APPLE_HEALTH_AGENT_ID or pass --force-new."
                )

            base_version = agent_body.get("version")
            old_llm = _llm_id_of(agent_body)
            # If the latest version is already a draft, reuse it; otherwise fork one.
            if agent_body.get("is_published") is False:
                draft_version = base_version
                draft_body = agent_body
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Reusing existing draft version {draft_version}"
                    )
                )
            else:
                draft_version, draft_body, draft_err = _create_agent_version(
                    current, base_version
                )
                if draft_version is None:
                    raise CommandError(
                        draft_err
                        or f"Could not create draft version for agent {current}."
                    )
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Created draft version {draft_version} "
                        f"(from published v{base_version})"
                    )
                )

            # After versions exist, Retell forbids swapping response_engine.
            # Update the draft LLM in place instead.
            llm_id = _llm_id_of(draft_body) or old_llm
            if not llm_id:
                raise CommandError(
                    f"Pinned agent {current} draft has no llm_id."
                )
            ok, upd_err = _update_llm(
                llm_id,
                prompt,
                greeting,
                flow=_FLOW_APPLE_HEALTH,
            )
            if not ok:
                raise CommandError(upd_err or "Failed to update Retell LLM.")
            self.stdout.write(self.style.SUCCESS(f"Updated draft LLM {llm_id}"))

            # Keep agent display name + speech latency + webhook on the draft.
            speech = _agent_call_settings(_FLOW_APPLE_HEALTH)
            webhook = _retell_webhook_url()
            draft_patch = {
                "agent_name": APPLE_HEALTH_AGENT_NAME,
                "begin_message_delay_ms": speech.get("begin_message_delay_ms"),
                "responsiveness": speech.get("responsiveness"),
                "enable_dynamic_responsiveness": speech.get(
                    "enable_dynamic_responsiveness"
                ),
                "interruption_sensitivity": speech.get(
                    "interruption_sensitivity"
                ),
                "stt_mode": speech.get("stt_mode"),
            }
            if webhook:
                draft_patch["webhook_url"] = webhook
                draft_patch["webhook_events"] = [
                    "call_started",
                    "call_ended",
                    "call_analyzed",
                ]
            st_name, _body, name_err = _retell_request(
                "PATCH",
                f"/update-agent/{current}",
                json_body=draft_patch,
                params={"version": str(draft_version)},
            )
            if st_name >= 400:
                self.stdout.write(
                    self.style.WARNING(
                        f"Could not update agent draft settings ({name_err or st_name})."
                    )
                )
            else:
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Draft agent_name/speech set to {APPLE_HEALTH_AGENT_NAME}"
                    )
                )

            # Publish the same agent_id draft (no new agent).
            ok, pub_err = _publish_agent_version(current, draft_version)
            if not ok:
                raise CommandError(pub_err or "Failed to publish agent draft.")
            self.stdout.write(
                self.style.SUCCESS(
                    f"Published existing agent {current} "
                    f"(version={draft_version})"
                )
            )
            self.stdout.write(
                self.style.SUCCESS(
                    "No new agent_id created — outbound calls reuse this pin."
                )
            )
            return

        # First-time (or --force-new): create once, then pin.
        llm_id, llm_err = _create_llm(
            APPLE_HEALTH_LLM_NAME,
            prompt,
            greeting,
            flow=_FLOW_APPLE_HEALTH,
        )
        if not llm_id:
            raise CommandError(llm_err or "Failed to create Retell LLM.")
        self.stdout.write(self.style.SUCCESS(f"Created LLM {llm_id}"))

        agent_id, agent_err = _create_agent(
            APPLE_HEALTH_AGENT_NAME,
            llm_id,
            flow=_FLOW_APPLE_HEALTH,
        )
        if not agent_id:
            raise CommandError(agent_err or "Failed to create Retell agent.")
        self.stdout.write(self.style.SUCCESS(f"Created+published agent {agent_id}"))

        if options.get("skip_env_write"):
            self.stdout.write(
                self.style.WARNING(
                    f"Skipped .env write. Set FORM_FILLER_APPLE_HEALTH_AGENT_ID={agent_id}"
                )
            )
            return

        env_path = _update_env_agent_id(agent_id)
        self.stdout.write(
            self.style.SUCCESS(
                f"Pinned {agent_id} in {env_path} "
                f"(previous={current or 'none'})"
            )
        )
