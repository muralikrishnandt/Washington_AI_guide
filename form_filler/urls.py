from django.urls import path

from form_filler.views import (
    FormFillerCallStatusView,
    FormFillerReportsCallDetailView,
    FormFillerReportsCallsView,
    FormFillerReportsSummaryView,
    FormFillerRetellFunctionView,
    FormFillerRetellWebhookView,
    FormFillerTwilioSmsWebhookView,
    PlaceFormFillerCallView,
)

urlpatterns = [
    path(
        "outbound/",
        PlaceFormFillerCallView.as_view(),
        name="form-filler-retell-outbound",
    ),
    path(
        "call-status/",
        FormFillerCallStatusView.as_view(),
        name="form-filler-call-status",
    ),
    path(
        "retell-webhook/",
        FormFillerRetellWebhookView.as_view(),
        name="form-filler-retell-webhook",
    ),
    path(
        "retell-function/",
        FormFillerRetellFunctionView.as_view(),
        name="form-filler-retell-function",
    ),
    path(
        "twilio-sms/",
        FormFillerTwilioSmsWebhookView.as_view(),
        name="form-filler-twilio-sms",
    ),
    path(
        "reports/summary/",
        FormFillerReportsSummaryView.as_view(),
        name="form-filler-reports-summary",
    ),
    path(
        "reports/calls/",
        FormFillerReportsCallsView.as_view(),
        name="form-filler-reports-calls",
    ),
    path(
        "reports/calls/<str:call_id>/",
        FormFillerReportsCallDetailView.as_view(),
        name="form-filler-reports-call-detail",
    ),
]
