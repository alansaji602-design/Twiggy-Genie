
import os
import hmac

from fastapi import Header, HTTPException

def verify_internal_api_key(
    x_internal_api_key: str | None = Header(default=None)
):
    expected_key = os.getenv("TWIGGY_INTERNAL_API_KEY")

    if not expected_key:
        raise HTTPException(
            status_code=500,
            detail="Internal API key is not configured"
        )

    if (
        not x_internal_api_key
        or not hmac.compare_digest(x_internal_api_key, expected_key)
    ):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized internal service request"
        )

    return True