from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.projects.serializers import ProjectSerializer
from apps.projects.services import ProjectService
from services.gemini.client import GeminiService, GeminiServiceError
from services.generation.validator import CodeValidationError, CodeValidator

from .serializers import DescriptionGenerationSerializer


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