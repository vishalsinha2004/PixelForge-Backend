import logging
import os

import jwt
from django.conf import settings
from django.contrib.auth.models import User
from jwt import PyJWKClient
from rest_framework import authentication
from rest_framework.exceptions import AuthenticationFailed

logger = logging.getLogger(__name__)
_jwks_client = None


def _get_jwks_client() -> PyJWKClient:
    global _jwks_client
    if _jwks_client is None:
        supabase_url = (
            getattr(settings, "SUPABASE_URL", "") or os.getenv("SUPABASE_URL", "")
        ).rstrip("/")
        if not supabase_url:
            raise AuthenticationFailed("SUPABASE_URL is not configured on the backend.")
        jwks_url = f"{supabase_url}/auth/v1/.well-known/jwks.json"
        _jwks_client = PyJWKClient(jwks_url, cache_keys=True)
    return _jwks_client


class SupabaseJWTAuthentication(authentication.BaseAuthentication):
    def authenticate_header(self, request):
        return "Bearer"

    def _decode_token(self, token: str) -> dict:
        header = jwt.get_unverified_header(token)
        alg = header.get("alg", "HS256")

        if alg == "HS256":
            return jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                audience="authenticated",
                leeway=60,
            )

        signing_key = _get_jwks_client().get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=[alg],
            audience="authenticated",
            leeway=60,
        )

    def authenticate(self, request):
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            return None

        token = auth_header.split(" ", 1)[1].strip()
        if not token:
            return None

        try:
            payload = self._decode_token(token)
            user_id = payload.get("sub")
            if not user_id:
                raise AuthenticationFailed("Token missing subject claim.")

            email = payload.get("email", "")
            user, created = User.objects.get_or_create(
                username=user_id,
                defaults={"email": email},
            )
            if not created and email and not user.email:
                user.email = email
                user.save(update_fields=["email"])

            return (user, token)

        except jwt.ExpiredSignatureError as exc:
            raise AuthenticationFailed("Token has expired.") from exc
        except jwt.PyJWTError as exc:
            logger.warning("Supabase JWT verification failed: %s", exc)
            raise AuthenticationFailed("Invalid token.") from exc