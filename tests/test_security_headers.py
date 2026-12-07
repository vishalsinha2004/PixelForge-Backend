import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_api_responses_include_security_headers():
    client = APIClient()
    response = client.get("/api/v1/health/")

    assert response.status_code == 200
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["X-Frame-Options"] == "DENY"
    assert response["Referrer-Policy"] == "strict-origin-when-cross-origin"