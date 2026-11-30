from rest_framework import serializers


class DescriptionGenerationSerializer(serializers.Serializer):
    project_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    description = serializers.CharField(min_length=10, max_length=4000)
    category = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    style = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    primary_color = serializers.CharField(
        max_length=50, required=False, allow_blank=True, default=""
    )
    secondary_color = serializers.CharField(
        max_length=50, required=False, allow_blank=True, default=""
    )
    responsive = serializers.BooleanField(required=False, default=True)
    additional_requirements = serializers.CharField(
        max_length=2000, required=False, allow_blank=True, default=""
    )

    def validate_description(self, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 10:
            raise serializers.ValidationError(
                "Please provide a website description of at least 10 characters."
            )
        return cleaned


class ScreenshotGenerationSerializer(serializers.Serializer):
    screenshot = serializers.FileField()
    project_name = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    additional_instructions = serializers.CharField(
        max_length=2000, required=False, allow_blank=True, default=""
    )