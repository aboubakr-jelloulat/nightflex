from fastapi import FastAPI

from src.routes import auth, health

app = FastAPI(title="auth-service")


@app.get("/")
async def root() -> dict:
    return {"status": "ok", "service": "auth-service"}


app.include_router(health.router)
app.include_router(auth.router)