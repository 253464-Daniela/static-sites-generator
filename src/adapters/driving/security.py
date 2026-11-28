import hmac
from typing import Optional

from fastapi import Header, HTTPException, status

from src.config import get_internal_service_key


def require_internal_key(
    x_internal_key: Optional[str] = Header(default=None, alias="X-Internal-Key"),
) -> str:
    """Enforces X-Internal-Key with constant-time comparison and fail-closed behavior."""
    expected_key = get_internal_service_key()
    if not expected_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Internal service authentication is not configured",
        )
    if not x_internal_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Internal-Key header",
        )
    if not hmac.compare_digest(x_internal_key, expected_key):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid X-Internal-Key header",
        )
    return x_internal_key
