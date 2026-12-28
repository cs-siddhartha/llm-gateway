"""Usage reporting endpoints."""

from fastapi import APIRouter, Depends

from app.api.dependencies import require_gateway_token
from app.api.schemas.usage import UsageReport
from app.services.accounting.budget import usage_today

router = APIRouter()


@router.get(
    "/usage",
    dependencies=[Depends(require_gateway_token)],
    response_model=UsageReport,
    responses={
        401: {"description": "A valid gateway bearer token is required."},
        503: {"description": "Usage accounting is unavailable."},
    },
)
def get_usage() -> dict:
    """Return the shared UTC day's usage and budget."""
    return usage_today()
