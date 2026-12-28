"""Provider credential endpoints for the standalone backend."""

from fastapi import APIRouter, Depends, Response

from app.api.dependencies import require_gateway_token
from app.api.schemas.providers import ProviderId, ProviderKey
from app.repositories.provider_keys import remove_key, save_key
from app.services.providers import ProviderSettings, list_provider_settings

router = APIRouter(
    prefix="/api/providers",
    dependencies=[Depends(require_gateway_token)],
    responses={
        401: {"description": "A valid gateway bearer token is required."},
        503: {"description": "Provider settings are unavailable."},
    },
)


@router.get("")
def list_providers(response: Response) -> list[ProviderSettings]:
    """Return the current routes and the source of each credential."""
    response.headers["Cache-Control"] = "no-store"
    return list_provider_settings()


@router.put("/{provider}/key", status_code=204)
def set_provider_key(provider: ProviderId, body: ProviderKey) -> None:
    """Save an API key that subsequent gateway requests can use."""
    save_key(provider, body.api_key.get_secret_value())


@router.delete("/{provider}/key", status_code=204)
def clear_provider_key(provider: ProviderId) -> None:
    """Clear the saved override and let the environment key take effect."""
    remove_key(provider)
