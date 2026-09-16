from contextlib import AsyncExitStack, asynccontextmanager
from fastapi import FastAPI
from routes import discovery_routes, torrent_routes, social_routes


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with AsyncExitStack() as stack:
        await stack.enter_async_context(discovery_routes.discovery_lifespan(app))
        await stack.enter_async_context(torrent_routes.torrent_lifespan(app))
        await stack.enter_async_context(social_routes.social_lifespan(app))
        yield


app = FastAPI(title="Nightflex API Gateway", lifespan=lifespan)

app.include_router(discovery_routes.router)
app.include_router(torrent_routes.router)
app.include_router(social_routes.router)
