from fastapi import APIRouter
from src.app.oauth.flow import build_router
from src.app.oauth.registry import PROVIDERS

router = APIRouter()
for provider in PROVIDERS.values():
    router.include_router(build_router(provider))
