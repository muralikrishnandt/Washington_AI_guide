# -*- coding: utf-8 -*-
from unittest import mock

from django.test import SimpleTestCase

from form_filler.apple_health_prompt import apple_health_prompt
from form_filler import retell_services


class ThreeOptionsPromptTests(SimpleTestCase):
    def test_offers_three_ways_not_four(self):
        prompt = apple_health_prompt()
        self.assertIn("three ways", prompt)
        self.assertNotIn("four ways", prompt)
        self.assertNotIn("OPTION 4", prompt)
        self.assertNotIn("start_ai_form_fill", prompt)
        self.assertNotIn("enter_form_answer", prompt)
        self.assertNotIn("send_how_to_video_sms", prompt)
        self.assertNotIn("finish_video_self_serve", prompt)
        self.assertIn("S8 option 2 AI guide start", prompt)
        self.assertIn("S9 option 3 AI form filler unavailable", prompt)
        self.assertIn("AI form filler isn't available right now", prompt)
        self.assertNotIn("text you a how-to video", prompt)
        self.assertIn("PATIENT-INITIATED (any time in the call", prompt)
        self.assertIn("even before they pick a help option", prompt)
        self.assertIn("Do NOT require them to choose option 2 first", prompt)
        tool = retell_services._send_washington_connection_link_sms_tool()
        self.assertIn("even before they choose a help option", tool["description"])

    def test_ai_consent_replaces_good_time(self):
        prompt = apple_health_prompt()
        self.assertIn("AI CONSENT GATE", prompt)
        self.assertIn(
            "are you comfortable continuing with me as an AI assistant?",
            prompt,
        )
        self.assertIn("Alright, I'd be happy to help you with that. There are three ways", prompt)
        self.assertIn(
            "I'm transferring you to a live agent who will help you",
            prompt,
        )
        self.assertIn("FORBIDDEN on AI-consent NO: S2u re-ask, S6 confirm", prompt)
        self.assertIn("INTENT FLEXIBILITY", prompt)
        self.assertIn("I want to talk to the real person", prompt)
        self.assertIn("blank silent line", prompt)
        self.assertIn("FIRST SAY EXACTLY S7a", prompt)
        self.assertIn("acknowledge the transfer", prompt)
        self.assertIn("MID-CALL LIVE AGENT ONLY PLACE FOR S6", prompt)
        self.assertIn("actually not", prompt)
        self.assertIn('Do NOT ask "Is now a good time?"', prompt)
        self.assertIn("Asking \"Is now a good time?\" → Forbidden.", prompt)
        self.assertIn("MID-CALL LIVE AGENT", prompt)
        self.assertIn("S7a AI-consent NO", prompt)
        self.assertIn("This call is recorded.", prompt)
        self.assertIn(
            "Do NOT ask about renewal before English comfort + AI consent",
            prompt,
        )
        self.assertIn("ENGLISH COMFORT GATE", prompt)
        self.assertIn("Are you comfortable continuing in English?", prompt)
        self.assertIn("MID-CALL LANGUAGE SWITCH CONSENT", prompt)
        self.assertIn(
            "Do you want to switch from {current_language} to {requested_language}?",
            prompt,
        )  # rendered from escaped f-string placeholders
        self.assertIn("Opening language choice does NOT require", prompt)

    def test_renewal_status_gate(self):
        prompt = apple_health_prompt()
        self.assertIn("RENEWAL STATUS GATE", prompt)
        self.assertIn("Washington Connection", prompt)
        self.assertIn(
            "Have you already completed your renewal through Washington Connection",
            prompt,
        )
        self.assertIn(
            "That's great. Thank you for letting me know. Have a wonderful day. Goodbye.",
            prompt,
        )
        self.assertIn("S3y already completed renewal", prompt)
        self.assertIn("call end_call in this same turn", prompt)
        self.assertIn("only people who have NOT completed renewal continue", prompt)
        self.assertIn("S4 after renewal NO", prompt)
        self.assertIn("I have already renewed", prompt)
        self.assertIn("OPENING ORDER", prompt)

    def test_your_needs_bundled_and_hangup_ban(self):
        prompt = apple_health_prompt()
        self.assertIn("Your Needs bundled MSP + Attention", prompt)
        self.assertIn("tell me whether you tapped Yes or No", prompt)
        self.assertIn("AI GUIDE HANGUP BAN", prompt)
        self.assertIn("GUIDE SPEED", prompt)

    def test_zip_code_page_intro(self):
        prompt = apple_health_prompt()
        self.assertIn("This is the ZIP Code page.", prompt)
        self.assertIn("which local office should handle your Medicaid / Apple Health application", prompt)
        self.assertIn("This is the Introduction page.", prompt)

    def test_your_address_bundled_blocks(self):
        prompt = apple_health_prompt()
        self.assertIn("YOUR ADDRESS (homeless here + two address blocks", prompt)
        self.assertIn("HOMELESS / ACP (Address page ONLY)", prompt)
        self.assertIn("Enter your home address — the proper street name", prompt)
        self.assertIn("Same as home address above", prompt)
        self.assertIn("Do NOT guide Firm Name, Street 1, Street 2, City, State, or ZIP one-by-one", prompt)

    def test_contact_information_bundled_blocks(self):
        prompt = apple_health_prompt()
        self.assertIn("CONTACT INFORMATION (two bundled turns", prompt)
        self.assertIn("This is the page which collects contact information", prompt)
        self.assertIn("Enter the primary phone number and the type from the dropdown", prompt)
        self.assertIn("both are optional", prompt)

    def test_household_questions_page1_two_sections(self):
        prompt = apple_health_prompt()
        self.assertIn("HOUSEHOLD QUESTIONS (Page 1/2) — TWO turns, ONE page", prompt)
        self.assertIn("MONEY BLOCK", prompt)
        self.assertIn("those three amounts are entered", prompt)
        self.assertIn("FORBIDDEN: also asking where they live in this same turn", prompt)
        self.assertIn("Do NOT read all four questions in one speech", prompt)

    def test_completion_phrases_include_over_and_its_done(self):
        prompt = apple_health_prompt()
        self.assertIn("CLEAR COMPLETION", prompt)
        self.assertIn("yeah its over", prompt)
        self.assertIn("its done", prompt)
        self.assertIn('asking again "Have you finished?"', prompt)

    def test_household_questions_page2_bundled(self):
        prompt = apple_health_prompt()
        self.assertIn("HOUSEHOLD QUESTIONS (Page 2/2) — three turns, ONE page", prompt)
        self.assertIn("will you need an interpreter?", prompt)
        self.assertIn("Still on this page", prompt)
        self.assertIn("FORBIDDEN: Tap Next here", prompt)
        self.assertIn("unpaid medical bills for any of the past two months", prompt)
        self.assertIn("Alternative Living Facility, At Home, Group Home, or Other", prompt)
        self.assertIn('Forbidden: saying "Not At Home"', prompt)
        self.assertIn('FORBIDDEN: "I am Homeless" (that is Address page only)', prompt)
        self.assertIn("HOMELESS / ACP (Address page ONLY)", prompt)

    def test_about_you_four_turns_no_skip(self):
        prompt = apple_health_prompt()
        self.assertIn("ABOUT YOU (four turns — never skip DOB/marital/gender/SSN)", prompt)
        self.assertIn("first name, middle initial", prompt)
        self.assertIn("Include this person in benefits?", prompt)
        self.assertIn("date of birth, choose marital status", prompt)
        self.assertIn("Social Security Number — type it on the site only", prompt)
        self.assertIn("FORBIDDEN: skipping date of birth, marital status, gender, or SSN", prompt)

    def test_questions_about_four_context_groups(self):
        prompt = apple_health_prompt()
        self.assertIn("QUESTIONS ABOUT [PERSON] — four context groups; never skip", prompt)
        self.assertIn("ID + INSURANCE", prompt)
        self.assertIn("CITIZEN + VOTER", prompt)
        self.assertIn("RESIDENCY", prompt)
        self.assertIn("HISPANIC + RACE", prompt)
        self.assertIn("FORBIDDEN: skipping voter registration", prompt)

    def test_client_questions_page_specific_pacing(self):
        prompt = apple_health_prompt()
        self.assertIn("usually NO page 2/5", prompt)
        self.assertIn("Page 1/5 — TWO SEPARATE turns", prompt)
        self.assertIn("Page 3/5 — ONE clubbed turn", prompt)
        self.assertIn("Page 4/5 — TWO SEPARATE turns", prompt)
        self.assertIn("Page 5/5 — ONE clubbed turn", prompt)
        self.assertIn("a boarder?", prompt)
        self.assertIn("on strike?", prompt)
        self.assertIn("sponsored alien?", prompt)
        self.assertIn("temporarily out of the home?", prompt)
        self.assertIn(
            'FORBIDDEN: "complete all the Yes or No questions on this page"',
            prompt,
        )

    def test_authorized_representative_five_pieces(self):
        prompt = apple_health_prompt()
        self.assertIn("AUTHORIZED REPRESENTATIVE (explain → Yes/No → if Yes, five pieces)", prompt)
        self.assertIn("most people do not have one", prompt)
        self.assertIn("Street address is optional", prompt)
        self.assertIn("Mailing address is also optional", prompt)
        self.assertIn("is this person your legal guardian?", prompt)
        self.assertIn("court named them", prompt)
        self.assertIn("does this person have Power of Attorney?", prompt)
        self.assertIn("signed a legal paper", prompt)

    def test_income_employment_contextual_pieces(self):
        prompt = apple_health_prompt()
        self.assertIn("INCOME (EMPLOYMENT) — gate + contextual pieces when Yes", prompt)
        self.assertIn("Do NOT club the whole job form into one question", prompt)
        self.assertIn("WHO / SELF-EMPLOYMENT / EMPLOYER NAME", prompt)
        self.assertIn("EMPLOYER ADDRESS + PHONE", prompt)
        self.assertIn("START DATE", prompt)
        self.assertIn("PAY DETAILS", prompt)

    def test_other_income_explained_gate_and_branch(self):
        prompt = apple_health_prompt()
        self.assertIn("OTHER INCOME — explain gate + Yes branch", prompt)
        self.assertIn("money from a source other than a job", prompt)
        self.assertIn("TYPE / WHO / MONTHLY AMOUNT", prompt)
        self.assertIn("monthly gross amount before deductions", prompt)

    def test_electronic_signature_three_sections(self):
        prompt = apple_health_prompt()
        self.assertIn("ELECTRONIC SIGNATURE — three sections", prompt)
        self.assertIn("Keep Medicare Savings Program checked", prompt)
        self.assertIn("Cancel Application", prompt)
        self.assertIn("authorize HCA and DSHS to run asset verification", prompt)
        self.assertIn("Type the applicant's full name as the signature", prompt)
        self.assertIn("Don't read them to me", prompt)
        self.assertIn("Someone Else", prompt)
        self.assertIn("CONFIRMATION PAGE (after Submit", prompt)
        self.assertIn("tracking number", prompt)
        self.assertIn("no interview is required", prompt)
        self.assertIn("MyWABenefits", prompt)


class AiConsentGateTests(SimpleTestCase):
    def test_yes_to_consent_is_not_live_choice(self):
        self.assertFalse(retell_services._is_live_agent_choice("yes"))
        self.assertFalse(retell_services._is_live_agent_choice("okay"))
        self.assertFalse(retell_services._is_ai_consent_decline("yes"))
        self.assertFalse(retell_services._is_ai_consent_decline("sure"))

    def test_no_to_consent_is_decline(self):
        self.assertTrue(retell_services._is_ai_consent_decline("no"))
        self.assertTrue(retell_services._is_ai_consent_decline("actually not"))
        self.assertTrue(retell_services._is_ai_consent_decline("not really"))
        self.assertTrue(retell_services._is_ai_consent_decline("not comfortable"))
        self.assertTrue(retell_services._is_ai_consent_decline("I want a person"))
        self.assertTrue(
            retell_services._is_ai_consent_decline("No, I don't want to.")
        )
        self.assertTrue(
            retell_services._is_ai_consent_decline("I don't want to continue with AI")
        )
        self.assertTrue(
            retell_services._is_ai_consent_decline(
                "No. I want to talk to the real person."
            )
        )
        self.assertTrue(
            retell_services._is_ai_consent_decline(
                "I'd rather have a human help me"
            )
        )
        self.assertTrue(retell_services._is_live_agent_choice("talk to the real person"))
        self.assertTrue(
            retell_services._is_live_agent_choice("I want to talk to the real person")
        )
        self.assertFalse(
            retell_services._is_ai_consent_decline("Yeah, no problem, we can continue.")
        )
        self.assertTrue(retell_services._is_affirmative("sure, that works"))
        self.assertTrue(retell_services._is_affirmative("mm-hmm"))
        self.assertTrue(retell_services._is_negative("not really"))

    def test_consent_offer_detected(self):
        offered = [
            "Thank you. Before we get started, are you comfortable continuing "
            "with me as an AI assistant?"
        ]
        self.assertTrue(retell_services._ai_consent_was_offered(offered))
        self.assertFalse(retell_services._options_were_offered(offered))

    def test_approve_paths(self):
        consent_line = [
            "Before we get started, are you comfortable continuing with me as an AI assistant?"
        ]
        options_line = [
            "Alright, I'd be happy to help you with that. There are three ways we can do this. "
            "First, I can connect you with a live person who can walk you through the application. "
            "Second, I can stay on the call and guide you step by step while you fill out "
            "the application yourself. Or third, we have an AI form filler that can enter "
            "the information into the application for you, while you review it. "
            "Which would you prefer?"
        ]
        # Path A: AI-consent NO before options.
        options_ok = retell_services._options_were_offered(consent_line)
        live_ok = retell_services._is_live_agent_choice("no")
        consent_offered = retell_services._ai_consent_was_offered(consent_line)
        consent_declined = retell_services._is_ai_consent_decline("no")
        approved = (consent_offered and consent_declined and not options_ok) or (
            options_ok and live_ok
        )
        self.assertTrue(approved)

        # Yes to consent must NOT approve transfer.
        consent_declined = retell_services._is_ai_consent_decline("yes")
        live_ok = retell_services._is_live_agent_choice("yes")
        approved = (consent_offered and consent_declined and not options_ok) or (
            options_ok and live_ok
        )
        self.assertFalse(approved)

        # Path B: after options + live agent (varied wording).
        options_ok = retell_services._options_were_offered(options_line)
        live_ok = retell_services._is_live_agent_choice(
            "I want to talk to the real person"
        )
        approved = (False and False and not options_ok) or (options_ok and live_ok)
        self.assertTrue(options_ok)
        self.assertTrue(approved)

        # Path C: mid-call S6 confirm — bare yes is enough.
        s6_line = consent_line + [
            "Just to confirm — do you want me to connect you with a live agent now? "
            "Please say yes or no."
        ]
        entries = [
            {"role": "agent", "content": s6_line[-1]},
            {"role": "user", "content": "Yes."},
        ]
        # Build richer transcript: options earlier, then S6, then yes.
        entries = (
            [{"role": "agent", "content": options_line[0]}]
            + [{"role": "user", "content": "guide me"}]
            + [{"role": "agent", "content": s6_line[-1]}]
            + [{"role": "user", "content": "Yes."}]
        )
        approved, user_text, *_rest = retell_services._evaluate_live_agent_transfer_gate(
            entries
        )
        self.assertEqual(user_text, "Yes.")
        self.assertTrue(approved)


class LiveTransferGateTranscriptTests(SimpleTestCase):
    def test_plain_transcript_parses_roles(self):
        plain = (
            "Agent: Before we get started, are you comfortable continuing "
            "with me as an AI assistant?\n"
            "User: No.\n"
        )
        entries = retell_services._entries_from_plain_transcript(plain)
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["role"], "agent")
        self.assertEqual(entries[1]["role"], "user")
        self.assertEqual(entries[1]["content"], "No.")

    def test_prefers_function_payload_over_empty_get_call(self):
        # Retell get-call has no transcript mid-call; webhook `call` does.
        payload_call = {
            "call_id": "call_live_gate_payload",
            "transcript": (
                "Agent: Thank you. Before we get started, are you comfortable "
                "continuing with me as an AI assistant?\n"
                "User: No.\n"
            ),
            "retell_llm_dynamic_variables": {
                "live_agent_phone": "+15551234567",
            },
            "metadata": {"live_agent_phone": "+15551234567"},
        }
        empty_detail = {"call_id": "call_live_gate_payload"}
        entries = retell_services._pick_richest_transcript_entries(
            payload_call, empty_detail
        )
        (
            approved,
            user_text,
            options_ok,
            _live_ok,
            consent_offered,
            consent_declined,
        ) = retell_services._evaluate_live_agent_transfer_gate(entries)
        self.assertEqual(user_text, "No.")
        self.assertTrue(consent_offered)
        self.assertTrue(consent_declined)
        self.assertFalse(options_ok)
        self.assertTrue(approved)

    def test_request_live_agent_uses_payload_transcript(self):
        call = {
            "call_id": "call_live_gate_fn",
            "transcript": (
                "Agent: Hi, this is Maya.\n"
                "User: Yes.\n"
                "Agent: Thank you. Before we get started, are you comfortable "
                "continuing with me as an AI assistant?\n"
                "User: No.\n"
            ),
            "retell_llm_dynamic_variables": {
                "live_agent_phone": "+15551234567",
            },
            "metadata": {"live_agent_phone": "+15551234567"},
        }

        def _fake_fetch(_call_id):
            return {}

        def _fake_unlock(call_id, destination):
            self.assertEqual(call_id, "call_live_gate_fn")
            self.assertTrue(destination)
            return True, ""

        with (
            mock.patch.object(
                retell_services, "_fetch_call_detail", side_effect=_fake_fetch
            ),
            mock.patch.object(
                retell_services, "_unlock_live_transfer", side_effect=_fake_unlock
            ),
        ):
            result = retell_services.handle_retell_function(
                "request_live_agent_transfer",
                {},
                call,
            )
        self.assertTrue(result.get("ok"))
        self.assertTrue(result.get("approved"))


class FinishVideoGateTests(SimpleTestCase):
    def test_rejects_without_video_mark(self):
        result = retell_services.handle_retell_function(
            "finish_video_self_serve",
            {"user_reply_text": "Yes. I have clicked"},
            {"call_id": "call_guide_mode_test"},
        )
        self.assertFalse(result.get("ok"))
        self.assertFalse(result.get("ended"))
        self.assertEqual(result.get("reason"), "video_not_sent")
        self.assertIn("Do NOT hang up", result.get("message", ""))
        self.assertIn("Continue guiding", result.get("message", ""))
