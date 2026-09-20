from fastapi import FastAPI

from src.routes import auth, health, internal, profile, users

app = FastAPI(title="auth-service")


@app.get("/")
async def root() -> dict:
    return {"status": "ok", "service": "auth-service"}


app.include_router(health.router)
app.include_router(auth.router)
app.include_router(internal.router)
app.include_router(profile.router)
app.include_router(users.router)