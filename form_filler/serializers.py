from rest_framework import serializers


class PlaceFormFillerCallSerializer(serializers.Serializer):
    """Staff outbound Apple Health guide call — only these fields are accepted."""

    phone_number = serializers.CharField(max_length=32)
    name = serializers.CharField(
        max_length=120, required=False, allow_blank=True, default=""
    )
    date_of_birth = serializers.CharField(
        max_length=32, required=True, allow_blank=False
    )
    live_agent_name = serializers.CharField(
        max_length=120, required=False, allow_blank=True, default=""
    )
    live_agent_phone = serializers.CharField(
        max_length=32, required=False, allow_blank=True, default=""
    )
    live_agent_title = serializers.CharField(
        max_length=160, required=False, allow_blank=True, default=""
    )
    live_agent_hours = serializers.CharField(
        max_length=160, required=False, allow_blank=True, default=""
    )
