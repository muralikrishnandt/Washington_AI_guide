# -*- coding: utf-8 -*-
import json
import logging

from django.http import HttpResponse, JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView

from common.utils import CommonUtils
from form_filler.bulk_upload import parse_upload
from form_filler.call_reporting import (
    record_to_dict,
    reports_summary,
)
from form_filler.models import CallRecord
from form_filler.outreach_sms import handle_inbound_callback_sms
from form_filler.retell_services import (
    get_form_filler_call_status,
    handle_retell_function,
    handle_retell_webhook,
    place_form_filler_call,
)
from form_filler.serializers import PlaceFormFillerCallSerializer
from validators.Error import Error

logger = logging.getLogger(__name__)


@method_decorator(csrf_exempt, name="dispatch")
class PlaceFormFillerCallView(APIView):
    """Staff API: place an outbound Apple Health (Washington Connection) Retell call."""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    def post(self, request):
        serializer = PlaceFormFillerCallSerializer(data=request.data)
        if not serializer.is_valid():
            return CommonUtils.dispatch_failure(
                request,
                Error.INVALID_PARAMETERS,
                response=serializer.errors,
            )

        result = place_form_filler_call(
            phone_number=serializer.validated_data["phone_number"],
            name=serializer.validated_data.get("name") or "",
            date_of_birth=serializer.validated_data.get("date_of_birth") or "",
            live_agent_name=serializer.validated_data.get("live_agent_name") or "",
            live_agent_phone=serializer.validated_data.get("live_agent_phone") or "",
            live_agent_title=serializer.validated_data.get("live_agent_title") or "",
            live_agent_hours=serializer.validated_data.get("live_agent_hours") or "",
        )
        if not result.get("ok"):
            code = int(result.get("status_code") or status.HTTP_502_BAD_GATEWAY)
            identifier = (
                Error.INVALID_PARAMETERS if code < 500 else Error.INTERNAL_SERVER_ERROR
            )
            return CommonUtils.dispatch_failure(
                request,
                identifier,
                response=result.get("error") or "Failed to place call.",
                code=code,
            )

        return CommonUtils.dispatch_success(
            request,
            {
                "call_id": result["call_id"],
                "status": result.get("status") or "registered",
                "flow": "apple_health",
                "message": result.get("message")
                or "Apple Health Guide call placed through Retell AI.",
            },
            code=status.HTTP_200_OK,
        )


@method_decorator(csrf_exempt, name="dispatch")
class FormFillerBulkUploadView(APIView):
    """Staff API: parse Excel/CSV patient lists with flexible column headings."""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    def post(self, request):
        upload = request.FILES.get("file") or request.FILES.get("upload")
        if not upload:
            return CommonUtils.dispatch_failure(
                request,
                Error.INVALID_PARAMETERS,
                response="Upload an .xlsx or .csv file.",
            )

        filename = getattr(upload, "name", "") or "upload.csv"
        raw = upload.read()
        # Cap at ~5 MB to keep parsing snappy for demos.
        if len(raw) > 5 * 1024 * 1024:
            return CommonUtils.dispatch_failure(
                request,
                Error.INVALID_PARAMETERS,
                response="File is too large (max 5 MB).",
            )

        parsed = parse_upload(filename, raw)
        if not parsed.get("ok"):
            return CommonUtils.dispatch_failure(
                request,
                Error.INVALID_PARAMETERS,
                response=parsed.get("error") or "Could not parse the file.",
                extra={
                    "headers_found": parsed.get("headers_found") or [],
                    "mapped_fields": parsed.get("mapped_fields") or {},
                },
            )

        return CommonUtils.dispatch_success(
            request,
            {
                "filename": filename,
                "headers_found": parsed.get("headers_found") or [],
                "mapped_fields": parsed.get("mapped_fields") or {},
                "rows": parsed.get("rows") or [],
                "total": parsed.get("total") or 0,
                "valid_count": parsed.get("valid_count") or 0,
                "invalid_count": parsed.get("invalid_count") or 0,
            },
            code=status.HTTP_200_OK,
        )


@method_decorator(csrf_exempt, name="dispatch")
class FormFillerCallStatusView(APIView):
    """Staff API: refresh Retell call status for the UI call log."""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    def get(self, request):
        call_id = str(request.GET.get("call_id") or "").strip()
        result = get_form_filler_call_status(call_id)
        if not result.get("ok"):
            code = int(result.get("status_code") or status.HTTP_404_NOT_FOUND)
            return JsonResponse(
                {
                    "ok": False,
                    "call_id": call_id,
                    "error": result.get("error") or "Call not found.",
                },
                status=code,
            )
        return JsonResponse(
            {
                "ok": True,
                "call_id": result["call_id"],
                "status": result["status"],
                "retell_status": result.get("retell_status") or "",
                "disconnection_reason": result.get("disconnection_reason") or "",
            }
        )


@method_decorator(csrf_exempt, name="dispatch")
class FormFillerRetellWebhookView(APIView):
    """Retell call status / transcript webhook."""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    def post(self, request):
        try:
            payload = json.loads(request.body.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"ok": False}, status=400)
        if not isinstance(payload, dict):
            return JsonResponse({"ok": False}, status=400)
        try:
            handle_retell_webhook(payload)
        except Exception:
            logger.exception("Form filler Retell webhook failed")
        return JsonResponse({}, status=204)


@method_decorator(csrf_exempt, name="dispatch")
class FormFillerRetellFunctionView(APIView):
    """Retell custom function handler mid-call."""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    def post(self, request):
        try:
            payload = json.loads(request.body.decode("utf-8") or "{}")
        except Exception:
            return JsonResponse({"message": "Invalid JSON"}, status=400)
        if not isinstance(payload, dict):
            return JsonResponse({"message": "Invalid JSON"}, status=400)

        name = str(
            payload.get("name")
            or payload.get("function_name")
            or payload.get("tool_name")
            or ""
        ).strip()
        args = payload.get("args") if isinstance(payload.get("args"), dict) else {}
        if not args and isinstance(payload.get("arguments"), dict):
            args = payload.get("arguments") or {}
        if not args:
            args = {
                k: v
                for k, v in payload.items()
                if k
                not in (
                    "name",
                    "function_name",
                    "tool_name",
                    "call",
                    "args",
                    "arguments",
                )
            }
        call = payload.get("call") if isinstance(payload.get("call"), dict) else {}
        if not call and isinstance(payload.get("call_id"), str):
            call = {"call_id": payload.get("call_id")}

        try:
            result = handle_retell_function(name, args, call)
        except Exception:
            logger.exception("Form filler Retell function failed name=%s", name)
            result = {
                "ok": False,
                "message": (
                    "Tool error. Stay on the line and continue guiding. Do NOT hang up."
                ),
            }
        return JsonResponse(result, status=200)


@method_decorator(csrf_exempt, name="dispatch")
class FormFillerTwilioSmsWebhookView(APIView):
    """Twilio inbound SMS — callback timing replies (1 / 2 / 3 / CALL)."""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    def post(self, request):
        from_number = str(
            request.POST.get("From") or request.data.get("From") or ""
        ).strip()
        body = str(request.POST.get("Body") or request.data.get("Body") or "").strip()
        try:
            reply, meta = handle_inbound_callback_sms(
                from_number=from_number, body=body
            )
        except Exception:
            logger.exception("Twilio inbound SMS handler failed")
            reply, meta = (
                "Sorry — we could not process that. Reply 1, 2, 3, or CALL.",
                {"ok": False},
            )
        logger.info(
            "Twilio inbound SMS from=%s meta=%s",
            from_number[-4:] if len(from_number) >= 4 else from_number,
            meta,
        )
        # TwiML so Twilio accepts the webhook and sends the reply.
        safe = (
            (reply or "")
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )
        twiml = (
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f"<Response><Message>{safe}</Message></Response>"
            if safe
            else '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
        )
        return HttpResponse(twiml, content_type="application/xml", status=200)


@method_decorator(csrf_exempt, name="dispatch")
class FormFillerReportsSummaryView(APIView):
    """Dashboard summary cards for call reporting."""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    def get(self, request):
        try:
            days = int(request.GET.get("days") or 7)
        except (TypeError, ValueError):
            days = 7
        outcome = str(request.GET.get("outcome") or "").strip()
        renewal = str(request.GET.get("renewal") or "").strip()
        return JsonResponse(
            {
                "ok": True,
                **reports_summary(days=days, outcome=outcome, renewal=renewal),
            }
        )


@method_decorator(csrf_exempt, name="dispatch")
class FormFillerReportsCallsView(APIView):
    """Paginated call list for the reports dashboard."""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    def get(self, request):
        try:
            days = int(request.GET.get("days") or 7)
        except (TypeError, ValueError):
            days = 7
        days = max(1, min(days, 90))
        outcome = str(request.GET.get("outcome") or "").strip()
        renewal = str(request.GET.get("renewal") or "").strip()
        try:
            limit = min(100, max(1, int(request.GET.get("limit") or 50)))
        except (TypeError, ValueError):
            limit = 50
        from django.utils import timezone
        from datetime import timedelta

        since = timezone.now() - timedelta(days=days)
        qs = CallRecord.objects.filter(created_at__gte=since)
        from form_filler.call_reporting import outcome_filter_values

        outcome_values = outcome_filter_values(outcome)
        if outcome_values:
            qs = qs.filter(outcome__in=outcome_values)
        if renewal in {
            CallRecord.RENEWAL_ALREADY,
            CallRecord.RENEWAL_NEEDS,
        }:
            qs = qs.filter(renewal_status=renewal)
        rows = [record_to_dict(row) for row in qs[:limit]]
        return JsonResponse(
            {
                "ok": True,
                "days": days,
                "count": len(rows),
                "calls": rows,
            }
        )


@method_decorator(csrf_exempt, name="dispatch")
class FormFillerReportsCallDetailView(APIView):
    """Single call detail for the reports drawer."""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    def get(self, request, call_id: str):
        call_id = (call_id or "").strip()
        record = CallRecord.objects.filter(call_id=call_id).first()
        if not record:
            return JsonResponse(
                {"ok": False, "error": "Call not found.", "call_id": call_id},
                status=404,
            )
        return JsonResponse({"ok": True, "call": record_to_dict(record)})
