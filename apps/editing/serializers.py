from rest_framework import serializers


class AIEditRequestSerializer(serializers.Serializer):
    instruction = serializers.CharField(min_length=3, max_length=2000)
    html_content = serializers.CharField(required=False, allow_blank=True)
    css_content = serializers.CharField(required=False, allow_blank=True)
    js_content = serializers.CharField(required=False, allow_blank=True)
    auto_save = serializers.BooleanField(required=False, default=False)

    def validate_instruction(self, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise serializers.ValidationError("Please provide a clear editing instruction.")
        return cleaned