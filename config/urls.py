from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import include, path


def health(_request):
    return JsonResponse({"status": "ok", "service": "WT_AI_Guide"})


def call_ui(_request):
    return render(
        _request,
        "call.html",
        {
            "org_name": getattr(settings, "FORM_FILLER_ORG_NAME", "")
            or "Medicaid Assist",
            "how_to_video_link": getattr(
                settings, "FORM_FILLER_HOW_TO_VIDEO_LINK", ""
            )
            or "",
            "washington_connection_link": getattr(
                settings, "WASHINGTON_CONNECTION_LINK", ""
            )
            or "https://www.washingtonconnection.org/home/",
        },
    )


urlpatterns = [
    path("", call_ui, name="call-ui"),
    path("health/", health, name="health"),
    path("api/form-filler/", include(("form_filler.urls", "form_filler"))),
]
