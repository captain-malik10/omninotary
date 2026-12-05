"""Structured error responses: {"error": {"code", "message", "details"}}."""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler


class WorkflowError(exceptions.APIException):
    """A business/workflow rule blocked the action. Default HTTP 409.

    raise WorkflowError("double_booking", "The notary is already booked.", {"conflicts": [12]})
    """

    status_code = status.HTTP_409_CONFLICT
    default_code = "workflow_error"

    def __init__(self, code, message, details=None, status_code=None):
        super().__init__(detail=message, code=code)
        self.error_code = code
        self.message = message
        self.details = details or {}
        if status_code:
            self.status_code = status_code


# Backwards-compatible alias used in Part 1 docs.
BusinessRuleViolation = WorkflowError


def _message_from(detail):
    if isinstance(detail, list) and detail:
        return _message_from(detail[0])
    if isinstance(detail, dict) and detail:
        key, val = next(iter(detail.items()))
        msg = _message_from(val)
        return msg if key in ("non_field_errors", "detail") else f"{key}: {msg}"
    return str(detail)


def custom_exception_handler(exc, context):
    if isinstance(exc, WorkflowError):
        return Response(
            {"error": {"code": exc.error_code, "message": exc.message, "details": exc.details}},
            status=exc.status_code,
        )
    if isinstance(exc, DjangoValidationError):
        exc = exceptions.ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)
    elif isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()

    response = exception_handler(exc, context)
    if response is None:
        return None

    detail = response.data
    if isinstance(exc, exceptions.ValidationError):
        code = "validation_error"
    elif isinstance(exc, exceptions.APIException):
        codes = exc.get_codes()
        code = codes if isinstance(codes, str) else exc.default_code
    else:
        code = "error"

    if isinstance(detail, dict) and set(detail.keys()) == {"detail"}:
        message, details = str(detail["detail"]), {}
    else:
        message, details = _message_from(detail), detail

    response.data = {"error": {"code": code, "message": message, "details": details}}
    return response


def error_response(code, message, details=None, http_status=status.HTTP_400_BAD_REQUEST):
    return Response({"error": {"code": code, "message": message, "details": details or {}}}, status=http_status)
