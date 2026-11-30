import io
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from apps.projects.models import Project
from services.gemini.client import GeneratedWebsiteSchema


def _make_test_image(fmt: str = "PNG", size: tuple[int, int] = (200, 150)) -> bytes:
    buffer = io.BytesIO()
    img = Image.new("RGB", size, color=(30, 41, 59))
    img.save(buffer, format=fmt)
    return buffer.getvalue()


VALID_VISION_SITE = GeneratedWebsiteSchema(
    title="Cloned SaaS Hero",
    summary="Replicated dark SaaS landing page from uploaded screenshot.",
    html_content=(
        "<!DOCTYPE html><html lang='en'><head><title>Cloned SaaS</title>"
        "<link rel='stylesheet' href='styles.css'></head>"
        "<body><header><h1>Cloned SaaS</h1></header>"
        "<script src='script.js' defer></script></body></html>"
    ),
    css_content="body { margin: 0; background: #0f172a; color: #f8fafc; }",
    js_content="console.log('ready');",
)


@pytest.mark.django_db
def test_screenshot_generation_requires_auth():
    client = APIClient()
    upload = SimpleUploadedFile("shot.png", _make_test_image("PNG"), content_type="image/png")
    response = client.post(
        "/api/v1/generation/screenshot/",
        {"screenshot": upload},
        format="multipart",
    )
    assert response.status_code in (401, 403)


@pytest.mark.django_db
@patch("apps.generation.views.GeminiService.generate_website_from_screenshot")
def test_screenshot_generation_creates_project(mock_vision):
    mock_vision.return_value = VALID_VISION_SITE
    user = User.objects.create_user(username="vision-user-1")

    client = APIClient()
    client.force_authenticate(user=user)

    upload = SimpleUploadedFile("design.png", _make_test_image("PNG"), content_type="image/png")
    response = client.post(
        "/api/v1/generation/screenshot/",
        {
            "screenshot": upload,
            "project_name": "From Screenshot",
            "additional_instructions": "Use slightly larger hero text.",
        },
        format="multipart",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "From Screenshot"
    assert body["version_count"] == 1
    assert "<h1>Cloned SaaS</h1>" in body["latest_version"]["html_content"]
    assert Project.objects.filter(user=user, name="From Screenshot").exists()


@pytest.mark.django_db
def test_screenshot_rejects_invalid_file_bytes():
    user = User.objects.create_user(username="vision-user-2")
    client = APIClient()
    client.force_authenticate(user=user)

    fake_file = SimpleUploadedFile("evil.png", b"not-an-actual-image", content_type="image/png")
    response = client.post(
        "/api/v1/generation/screenshot/",
        {"screenshot": fake_file},
        format="multipart",
    )

    assert response.status_code == 400
    assert "valid or readable image" in response.json()["detail"]


@pytest.mark.django_db
def test_screenshot_rejects_unsupported_format():
    user = User.objects.create_user(username="vision-user-3")
    client = APIClient()
    client.force_authenticate(user=user)

    gif_file = SimpleUploadedFile("anim.gif", _make_test_image("GIF"), content_type="image/gif")
    response = client.post(
        "/api/v1/generation/screenshot/",
        {"screenshot": gif_file},
        format="multipart",
    )

    assert response.status_code == 400
    assert "PNG, JPEG, and WebP" in response.json()["detail"]


@pytest.mark.django_db
def test_screenshot_rejects_tiny_image():
    user = User.objects.create_user(username="vision-user-4")
    client = APIClient()
    client.force_authenticate(user=user)

    tiny_png = SimpleUploadedFile(
        "tiny.png", _make_test_image("PNG", size=(20, 20)), content_type="image/png"
    )
    response = client.post(
        "/api/v1/generation/screenshot/",
        {"screenshot": tiny_png},
        format="multipart",
    )

    assert response.status_code == 400
    assert "too small" in response.json()["detail"]