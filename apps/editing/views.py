from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.projects.models import Project
from apps.projects.serializers import ProjectVersionSerializer
from apps.projects.services import ProjectService
from services.editing.patch_service import PatchService
from services.gemini.client import GeminiService, GeminiServiceError
from services.generation.validator import CodeValidationError

from .serializers import AIEditRequestSerializer


class AIEditProjectView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, project_id):
        project = get_object_or_404(Project, id=project_id, user=request.user)
        latest_version = project.versions.first()

        serializer = AIEditRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        current_html = data.get(
            "html_content", latest_version.html_content if latest_version else ""
        )
        current_css = data.get(
            "css_content", latest_version.css_content if latest_version else ""
        )
        current_js = data.get(
            "js_content", latest_version.js_content if latest_version else ""
        )

        gemini = GeminiService()
        try:
            edit_proposal = gemini.edit_website(
                instruction=data["instruction"],
                html_content=current_html,
                css_content=current_css,
                js_content=current_js,
            )
            patch = PatchService.apply_targeted_edit(
                current_html=current_html,
                current_css=current_css,
                current_js=current_js,
                edit=edit_proposal,
            )
        except GeminiServiceError as exc:
            return Response({"detail": str(exc)}, status=exc.status_code)
        except CodeValidationError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        saved_version = None
        if data["auto_save"] and patch.modified_files:
            saved_version = ProjectService.save_new_version(
                project=project,
                html_content=patch.html_content,
                css_content=patch.css_content,
                js_content=patch.js_content,
                prompt_used=f"AI Edit: {data['instruction']}",
            )

        return Response(
            {
                "change_summary": patch.change_summary,
                "modified_files": patch.modified_files,
                "diffs": patch.diffs,
                "html_content": patch.html_content,
                "css_content": patch.css_content,
                "js_content": patch.js_content,
                "saved_version": (
                    ProjectVersionSerializer(saved_version).data if saved_version else None
                ),
            },
            status=status.HTTP_200_OK,
        )