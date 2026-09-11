from contextlib import asynccontextmanager
from fastapi import FastAPI
from routes import discovery_routes

# Main entry point (shared)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with discovery_routes.discovery_lifespan(app):
        yield


app = FastAPI(title="Nightflex API Gateway", lifespan=lifespan)

app.include_router(discovery_routes.router)
