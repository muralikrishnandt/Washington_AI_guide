# -*- coding: utf-8 -*-
from django.test import SimpleTestCase, override_settings

from form_filler.outreach_sms import (
    build_outreach_sms,
    classify_outreach_kind,
    handle_inbound_callback_sms,
    maybe_send_call_outreach_sms,
    reset_outreach_state_for_tests,
)


class ClassifyOutreachKindTests(SimpleTestCase):
    def test_not_attended_reasons(self):
        for reason in (
            "dial_no_answer",
            "dial_busy",
            "user_declined",
            "voicemail_reached",
        ):
            self.assertEqual(
                classify_outreach_kind(reason, call_status="not_connected"),
                "not_attended",
            )

    def test_mid_call_reasons(self):
        for reason in ("user_hangup", "inactivity", "max_duration_reached"):
            self.assertEqual(
                classify_outreach_kind(reason, call_status="ended", transcript="hi"),
                "mid_call",
            )

    def test_skip_when_application_submitted(self):
        transcript = (
            "You're on the confirmation page — your online application was submitted. "
            "Write down your tracking number."
        )
        self.assertIsNone(
            classify_outreach_kind(
                "user_hangup", call_status="ended", transcript=transcript
            )
        )

    def test_skip_agent_hangup_and_transfer(self):
        self.assertIsNone(classify_outreach_kind("agent_hangup", call_status="ended"))
        self.assertIsNone(classify_outreach_kind("call_transfer", call_status="ended"))
        self.assertIsNone(
            classify_outreach_kind("user_requested_dnc", call_status="ended")
        )


class SubmittedApplicationOutcomeTests(SimpleTestCase):
    def test_user_hangup_after_submit_is_completed(self):
        from form_filler.call_reporting import map_outcome
        from form_filler.models import CallRecord

        transcript = (
            "Agent: You're on the confirmation page — your online application was "
            "submitted. Write down or print your tracking number.\n"
            "User: Okay thanks."
        )
        self.assertEqual(
            map_outcome(
                status="ended",
                disconnection_reason="user_hangup",
                transcript=transcript,
            ),
            CallRecord.OUTCOME_COMPLETED,
        )

    def test_user_hangup_without_submit_still_dropped(self):
        from form_filler.call_reporting import map_outcome
        from form_filler.models import CallRecord

        self.assertEqual(
            map_outcome(
                status="ended",
                disconnection_reason="user_hangup",
                transcript="Agent: Enter the ZIP. User: Done.",
            ),
            CallRecord.OUTCOME_DROPPED,
        )


class BuildOutreachSmsTests(SimpleTestCase):
    @override_settings(
        FORM_FILLER_ORG_NAME="Medicaid Assist",
        FORM_FILLER_HOW_TO_VIDEO_LINK="https://example.com/video",
    )
    def test_not_attended_and_mid_call_differ(self):
        missed = build_outreach_sms(
            "not_attended",
            patient_name="Alex",
            video_link="https://example.com/video",
        )
        mid = build_outreach_sms(
            "mid_call",
            patient_name="Alex",
            video_link="https://example.com/video",
        )
        self.assertIn("wasn't answered or was declined", missed)
        self.assertIn("call ended before we finished", mid)
        self.assertNotEqual(missed, mid)
        for body in (missed, mid):
            self.assertIn("https://example.com/video", body)
            self.assertIn("1 - Morning", body)
            self.assertIn("2 - Afternoon", body)
            self.assertIn("3 - Evening", body)
            self.assertIn("CALL", body)


class OutreachSendDedupTests(SimpleTestCase):
    def setUp(self):
        reset_outreach_state_for_tests()

    @override_settings(
        FORM_FILLER_ORG_NAME="Medicaid Assist",
        FORM_FILLER_HOW_TO_VIDEO_LINK="https://example.com/video",
        TWILIO_ACCOUNT_SID="ACtest",
        TWILIO_AUTH_TOKEN="token",
        TWILIO_PHONE_NUMBER="+15551234567",
    )
    def test_sends_once_per_call(self):
        calls = {"n": 0}

        def fake_send(to_number, body, from_number=""):
            calls["n"] += 1
            return "SMfake", ""

        import form_filler.sms as sms_mod

        prev = sms_mod.send_twilio_sms
        sms_mod.send_twilio_sms = fake_send
        try:
            call = {
                "call_id": "call_test_1",
                "disconnection_reason": "dial_no_answer",
                "call_status": "not_connected",
                "to_number": "+15559876543",
                "direction": "outbound",
                "metadata": {"source": "form_filler_retell", "flow": "apple_health"},
                "retell_llm_dynamic_variables": {
                    "patient_name": "Alex",
                    "phone": "+15559876543",
                },
            }
            first = maybe_send_call_outreach_sms(call)
            second = maybe_send_call_outreach_sms(call)
            self.assertTrue(first.get("ok"))
            self.assertFalse(first.get("skipped"))
            self.assertEqual(first.get("kind"), "not_attended")
            self.assertTrue(second.get("skipped"))
            self.assertEqual(calls["n"], 1)
        finally:
            sms_mod.send_twilio_sms = prev


class InboundCallbackTests(SimpleTestCase):
    def setUp(self):
        reset_outreach_state_for_tests()
        from form_filler.outreach_sms import _remember_callback_pending

        _remember_callback_pending(
            "+15559876543",
            kind="not_attended",
            call_id="call_cb_1",
            patient_name="Alex",
        )

    def test_timing_option_1(self):
        reply, meta = handle_inbound_callback_sms(
            from_number="+15559876543", body="1"
        )
        self.assertIn("Morning", reply)
        self.assertEqual(meta.get("choice"), "1")
        self.assertTrue(meta.get("had_pending"))


class InboundCallbackDbFallbackTests(SimpleTestCase):
    """Server reload clears memory pending — recover from CallRecord outreach row."""

    def setUp(self):
        reset_outreach_state_for_tests()

    def test_marks_callback_from_call_record_when_memory_empty(self):
        from unittest import mock

        from form_filler.models import CallRecord

        record = mock.Mock()
        record.outreach_sms_kind = "mid_call"
        record.call_id = "call_db_fallback"
        record.patient_name = "Alex"
        record.phone = "+15559876543"
        record.phone_last4 = "6543"

        qs = mock.MagicMock()
        qs.exclude.return_value = qs
        qs.filter.return_value = qs
        qs.order_by.return_value = [record]

        with (
            mock.patch.object(CallRecord.objects, "exclude", return_value=qs),
            mock.patch(
                "form_filler.call_reporting.mark_callback_request"
            ) as mark,
        ):
            reply, meta = handle_inbound_callback_sms(
                from_number="+15559876543", body="1"
            )
        self.assertIn("Morning", reply)
        self.assertTrue(meta.get("had_pending"))
        self.assertEqual(meta.get("call_id"), "call_db_fallback")
        self.assertFalse(meta.get("from_memory"))
        mark.assert_called_once_with("call_db_fallback", "Morning (9am–12pm)")
