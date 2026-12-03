from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from apps.projects.services import ProjectService
from services.gemini.client import TargetedEditSchema


@pytest.mark.django_db
@patch("apps.editing.views.GeminiService.edit_website")
def test_targeted_css_edit_preserves_html_and_js_and_returns_diff(mock_edit):
    user = User.objects.create_user(username="edit-user-1")
    project = ProjectService.create_project(user=user, name="Editable Site")
    original = project.versions.first()

    mock_edit.return_value = TargetedEditSchema(
        change_summary="Changed body background to black and text to white.",
        modified_files=["styles.css"],
        html_content=None,
        css_content=original.css_content + "\nbody { background: #000; color: #fff; }\n",
        js_content=None,
    )

    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post(
        f"/api/v1/projects/{project.id}/edit/",
        {"instruction": "Change the background to black."},
        format="json",
    )

    assert response.status_code == 200
    body = response.json()
    assert body["modified_files"] == ["styles.css"]
    assert "styles.css" in body["diffs"]
    assert "+body { background: #000; color: #fff; }" in body["diffs"]["styles.css"]
    assert body["html_content"] == original.html_content
    assert body["js_content"] == original.js_content
    assert body["saved_version"] is None
    assert project.versions.count() == 1


@pytest.mark.django_db
@patch("apps.editing.views.GeminiService.edit_website")
def test_ai_edit_with_auto_save_creates_new_version(mock_edit):
    user = User.objects.create_user(username="edit-user-2")
    project = ProjectService.create_project(user=user, name="AutoSave Site")
    original = project.versions.first()

    mock_edit.return_value = TargetedEditSchema(
        change_summary="Added alert listener on load.",
        modified_files=["script.js"],
        html_content=None,
        css_content=None,
        js_content=original.js_content + "\ndocument.title = 'Updated';\n",
    )

    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post(
        f"/api/v1/projects/{project.id}/edit/",
        {"instruction": "Update the document title on load.", "auto_save": True},
        format="json",
    )

    assert response.status_code == 200
    assert response.json()["saved_version"]["version_number"] == 2
    assert project.versions.count() == 2


@pytest.mark.django_db
@patch("apps.editing.views.GeminiService.edit_website")
def test_invalid_ai_edit_does_not_corrupt_project(mock_edit):
    user = User.objects.create_user(username="edit-user-3")
    project = ProjectService.create_project(user=user, name="Protected Site")

    mock_edit.return_value = TargetedEditSchema(
        change_summary="Attempted to add React.",
        modified_files=["script.js"],
        html_content=None,
        css_content=None,
        js_content="import React from 'react';",
    )

    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post(
        f"/api/v1/projects/{project.id}/edit/",
        {"instruction": "Convert this to React.", "auto_save": True},
        format="json",
    )

    assert response.status_code == 422
    assert "React" in response.json()["detail"]
    assert project.versions.count() == 1


@pytest.mark.django_db
def test_ai_edit_blocks_non_owner():
    owner = User.objects.create_user(username="edit-owner")
    intruder = User.objects.create_user(username="edit-intruder")
    project = ProjectService.create_project(user=owner, name="Private Site")

    client = APIClient()
    client.force_authenticate(user=intruder)
    response = client.post(
        f"/api/v1/projects/{project.id}/edit/",
        {"instruction": "Change background to red."},
        format="json",
    )

    assert response.status_code == 404