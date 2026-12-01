# -*- coding: utf-8 -*-
"""Minimal response helpers for WT_AI_Guide."""

import logging

from rest_framework import status
from rest_framework.response import Response

from validators.Errorcode import ErrorCode
from validators.Errormessage import ErrorMessage


class CommonUtils:
    @staticmethod
    def dispatch_success(request, response, code=status.HTTP_200_OK, cookies=None):
        response_data = {"status": "success", "result": response}
        return Response(response_data, status=code)

    @staticmethod
    def dispatch_failure(
        request,
        identifier,
        response=None,
        code=status.HTTP_400_BAD_REQUEST,
        message_params=None,
        extra=None,
    ):
        error_code = getattr(ErrorCode, identifier, code)
        error_message = getattr(
            ErrorMessage, identifier, ErrorMessage.INTERNAL_SERVER_ERROR
        )
        if error_message and message_params:
            try:
                error_message = error_message.format(**message_params)
            except (KeyError, ValueError):
                pass

        errors = {"status": "failed", "code": error_code}
        if isinstance(response, str):
            errors["message"] = response
        elif response is None:
            errors["message"] = error_message
        else:
            errors["message"] = error_message
            errors["errors"] = response

        if isinstance(extra, dict):
            errors.update(extra)

        logger = logging.getLogger("failure")
        logger.debug(
            "Error: %s url=%s",
            errors.get("message"),
            getattr(request, "path", ""),
        )
        return Response(data=errors, status=code)
