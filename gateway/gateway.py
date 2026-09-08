from fastapi import FastAPI
from routes import discovery_routes

# Main entry point (shared)


app = FastAPI(title="Nightflex API Gateway")

app.include_router(discovery_routes.router)
