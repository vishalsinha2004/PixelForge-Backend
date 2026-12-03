from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.accounts.views import CurrentUserView, HealthCheckView
from apps.editing.views import AIEditProjectView
from apps.generation.views import (
    GenerateFromDescriptionView,
    GenerateFromScreenshotView,
)
from apps.projects.views import ProjectViewSet

router = DefaultRouter()
router.register(r"projects", ProjectViewSet, basename="project")

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="health-check"),
    path("auth/me/", CurrentUserView.as_view(), name="auth-me"),
    path(
        "generation/description/",
        GenerateFromDescriptionView.as_view(),
        name="generate-description",
    ),
    path(
        "generation/screenshot/",
        GenerateFromScreenshotView.as_view(),
        name="generate-screenshot",
    ),
    path(
        "projects/<uuid:project_id>/edit/",
        AIEditProjectView.as_view(),
        name="project-ai-edit",
    ),
    path("", include(router.urls)),
]