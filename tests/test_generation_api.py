from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from apps.projects.models import Project
from services.gemini.client import GeminiServiceError, GeneratedWebsiteSchema

VALID_GENERATED_SITE = GeneratedWebsiteSchema(
    title="Aurora Studio",
    summary="Minimalist dark portfolio website.",
    html_content=(
        "<!DOCTYPE html><html lang='en'><head><title>Aurora</title>"
        "<link rel='stylesheet' href='styles.css'></head>"
        "<body><h1>Aurora Studio</h1><script src='script.js' defer></script></body></html>"
    ),
    css_content="body { margin: 0; font-family: sans-serif; background: #0b0f19; color: #fff; }",
    js_content="document.addEventListener('DOMContentLoaded', () => {});",
)


@pytest.mark.django_db
def test_generate_from_description_requires_auth():
    client = APIClient()
    response = client.post(
        "/api/v1/generation/description/",
        {"description": "Build a modern portfolio website for a developer."},
        format="json",
    )
    assert response.status_code in (401, 403)


@pytest.mark.django_db
@patch("apps.generation.views.GeminiService.generate_website_from_description")
def test_generate_from_description_creates_project(mock_generate):
    mock_generate.return_value = VALID_GENERATED_SITE
    user = User.objects.create_user(username="gen-user-1")

    client = APIClient()
    client.force_authenticate(user=user)

    response = client.post(
        "/api/v1/generation/description/",
        {
            "project_name": "My Aurora Site",
            "description": "Create a sleek dark portfolio for a creative developer.",
            "style": "Minimalist",
            "primary_color": "#6366f1",
        },
        format="json",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "My Aurora Site"
    assert body["version_count"] == 1
    assert "<h1>Aurora Studio</h1>" in body["latest_version"]["html_content"]
    assert Project.objects.filter(user=user, name="My Aurora Site").exists()


@pytest.mark.django_db
@patch("apps.generation.views.GeminiService.generate_website_from_description")
def test_generate_rejects_forbidden_framework_code(mock_generate):
    mock_generate.return_value = GeneratedWebsiteSchema(
        title="Bad React Site",
        summary="Invalid output",
        html_content="<!DOCTYPE html><html><body><div id='root'></div></body></html>",
        css_content="body { color: black; }",
        js_content="import React from 'react'; console.log(React);",
    )
    user = User.objects.create_user(username="gen-user-2")

    client = APIClient()
    client.force_authenticate(user=user)

    response = client.post(
        "/api/v1/generation/description/",
        {"description": "Create a landing page for an AI startup."},
        format="json",
    )

    assert response.status_code == 422
    assert "React" in response.json()["detail"]
    assert Project.objects.filter(user=user).count() == 0


@pytest.mark.django_db
@patch("apps.generation.views.GeminiService.generate_website_from_description")
def test_generate_handles_gemini_rate_limit(mock_generate):
    mock_generate.side_effect = GeminiServiceError("Quota exceeded", status_code=429)
    user = User.objects.create_user(username="gen-user-3")

    client = APIClient()
    client.force_authenticate(user=user)

    response = client.post(
        "/api/v1/generation/description/",
        {"description": "Build a modern fashion e-commerce homepage."},
        format="json",
    )

    assert response.status_code == 429
    assert "Quota exceeded" in response.json()["detail"]