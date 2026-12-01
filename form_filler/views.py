# -*- coding: utf-8 -*-
import json
import logging

from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView

from common.utils import CommonUtils
from form_filler.retell_services import (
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
    """Retell tool: send Washington Connection link SMS mid-call."""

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
