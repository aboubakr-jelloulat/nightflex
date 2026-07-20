from fastapi import APIRouter

router = APIRouter()

@router.get("/torrent/health")
async def health():
    return "this app is healthy :-)"


