# -*- coding: utf-8 -*-
"""Persisted call reporting for Apple Health outreach."""

from django.db import models
from django.utils import timezone


class CallRecord(models.Model):
    """One outbound Maya / Apple Health call (and follow-up SMS state)."""

    OUTCOME_UNKNOWN = "unknown"
    OUTCOME_IN_PROGRESS = "in_progress"
    OUTCOME_ANSWERED = "answered"
    OUTCOME_NO_ANSWER = "no_answer"
    OUTCOME_DECLINED = "declined"
    OUTCOME_VOICEMAIL = "voicemail"
    OUTCOME_DROPPED = "dropped_mid_call"
    OUTCOME_TRANSFERRED = "transferred"
    OUTCOME_COMPLETED = "completed"
    OUTCOME_FAILED = "failed"
    OUTCOME_CHOICES = (
        (OUTCOME_UNKNOWN, "Unknown"),
        (OUTCOME_IN_PROGRESS, "In progress"),
        (OUTCOME_COMPLETED, "Completed"),
        (OUTCOME_ANSWERED, "Completed"),  # legacy; shown as Completed
        (OUTCOME_DROPPED, "Dropped mid-call"),
        (OUTCOME_NO_ANSWER, "Missed / no connect"),
        (OUTCOME_DECLINED, "Missed / no connect"),  # legacy
        (OUTCOME_VOICEMAIL, "Missed / no connect"),  # legacy
        (OUTCOME_TRANSFERRED, "Transferred"),
        (OUTCOME_FAILED, "Failed"),
    )

    STATUS_REGISTERED = "registered"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = (
        (STATUS_REGISTERED, "Registered"),
        (STATUS_IN_PROGRESS, "In progress"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
    )

    HELP_NONE = ""
    HELP_LIVE_AGENT = "live_agent"
    HELP_GUIDE = "guide"
    HELP_FORM_FILLER = "form_filler"
    HELP_VIDEO = "video"  # legacy (how-to video removed from offer)
    HELP_CHOICES = (
        (HELP_NONE, "—"),
        (HELP_LIVE_AGENT, "Live agent"),
        (HELP_GUIDE, "AI guide"),
        (HELP_FORM_FILLER, "AI form filler"),
        (HELP_VIDEO, "How-to video (legacy)"),
    )

    RENEWAL_UNKNOWN = ""
    RENEWAL_ALREADY = "already_renewed"
    RENEWAL_NEEDS = "needs_renewal"
    RENEWAL_CHOICES = (
        (RENEWAL_UNKNOWN, "—"),
        (RENEWAL_ALREADY, "Already renewed"),
        (RENEWAL_NEEDS, "Needs renewal"),
    )

    call_id = models.CharField(max_length=128, unique=True, db_index=True)
    patient_name = models.CharField(max_length=120, blank=True, default="")
    phone = models.CharField(max_length=32, blank=True, default="")
    phone_last4 = models.CharField(max_length=4, blank=True, default="")
    status = models.CharField(
        max_length=32, choices=STATUS_CHOICES, default=STATUS_REGISTERED, db_index=True
    )
    outcome = models.CharField(
        max_length=32, choices=OUTCOME_CHOICES, default=OUTCOME_UNKNOWN, db_index=True
    )
    disconnection_reason = models.CharField(max_length=64, blank=True, default="")
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    help_option = models.CharField(
        max_length=32, choices=HELP_CHOICES, blank=True, default=HELP_NONE
    )
    renewal_status = models.CharField(
        max_length=32,
        choices=RENEWAL_CHOICES,
        blank=True,
        default=RENEWAL_UNKNOWN,
        db_index=True,
    )
    video_sms_sent = models.BooleanField(default=False)
    wc_link_sms_sent = models.BooleanField(default=False)
    outreach_sms_kind = models.CharField(max_length=32, blank=True, default="")
    outreach_sms_sent_at = models.DateTimeField(null=True, blank=True)
    callback_requested = models.BooleanField(default=False)
    callback_timing = models.CharField(max_length=64, blank=True, default="")
    live_agent_name = models.CharField(max_length=120, blank=True, default="")
    direction = models.CharField(max_length=16, blank=True, default="outbound")
    transcript_preview = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.call_id} ({self.outcome})"

    @property
    def outcome_label(self) -> str:
        return dict(self.OUTCOME_CHOICES).get(self.outcome, self.outcome)

    @property
    def help_option_label(self) -> str:
        return dict(self.HELP_CHOICES).get(self.help_option, self.help_option or "—")

    @property
    def renewal_status_label(self) -> str:
        return dict(self.RENEWAL_CHOICES).get(
            self.renewal_status, self.renewal_status or "—"
        )
