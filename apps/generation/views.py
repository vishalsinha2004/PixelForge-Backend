from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.projects.serializers import ProjectSerializer
from apps.projects.services import ProjectService
from services.gemini.client import GeminiService, GeminiServiceError
from services.generation.image_validator import ImageValidationError, ImageValidator
from services.generation.validator import CodeValidationError, CodeValidator

from .serializers import DescriptionGenerationSerializer, ScreenshotGenerationSerializer


class GenerateFromDescriptionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = DescriptionGenerationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        gemini = GeminiService()
        try:
            generated = gemini.generate_website_from_description(
                description=data["description"],
                category=data["category"],
                style=data["style"],
                primary_color=data["primary_color"],
                secondary_color=data["secondary_color"],
                responsive=data["responsive"],
                additional_requirements=data["additional_requirements"],
            )
            CodeValidator.validate(
                generated.html_content,
                generated.css_content,
                generated.js_content,
            )
        except GeminiServiceError as exc:
            return Response({"detail": str(exc)}, status=exc.status_code)
        except CodeValidationError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        project_name = (data.get("project_name") or "").strip() or generated.title[:255]
        project = ProjectService.create_project(
            user=request.user,
            name=project_name,
            description=generated.summary,
            html_content=generated.html_content,
            css_content=generated.css_content,
            js_content=generated.js_content,
            prompt_used=data["description"],
        )

        return Response(ProjectSerializer(project).data, status=status.HTTP_201_CREATED)


class GenerateFromScreenshotView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        serializer = ScreenshotGenerationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            validated_image = ImageValidator.validate(data["screenshot"])
        except ImageValidationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        gemini = GeminiService()
        try:
            generated = gemini.generate_website_from_screenshot(
                image_bytes=validated_image.content,
                mime_type=validated_image.mime_type,
                additional_instructions=data["additional_instructions"],
            )
            CodeValidator.validate(
                generated.html_content,
                generated.css_content,
                generated.js_content,
            )
        except GeminiServiceError as exc:
            return Response({"detail": str(exc)}, status=exc.status_code)
        except CodeValidationError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        project_name = (data.get("project_name") or "").strip() or generated.title[:255]
        prompt_note = "Generated from screenshot"
        if data["additional_instructions"].strip():
            prompt_note = f"{prompt_note}: {data['additional_instructions'].strip()}"

        project = ProjectService.create_project(
            user=request.user,
            name=project_name,
            description=generated.summary,
            html_content=generated.html_content,
            css_content=generated.css_content,
            js_content=generated.js_content,
            prompt_used=prompt_note,
        )

        return Response(ProjectSerializer(project).data, status=status.HTTP_201_CREATED)