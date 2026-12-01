from django.urls import path

from form_filler.views import (
    FormFillerRetellFunctionView,
    FormFillerRetellWebhookView,
    PlaceFormFillerCallView,
)

urlpatterns = [
    path(
        "outbound/",
        PlaceFormFillerCallView.as_view(),
        name="form-filler-retell-outbound",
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
]
