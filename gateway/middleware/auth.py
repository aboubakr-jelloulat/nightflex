from fastapi import HTTPException, Header, status


async def get_current_user(authorization: str = Header(...)) -> str:
    scheme, _, token = authorization.partition(" ")

    print(f"****token: {token}\n****scheme: {scheme}\n****authorization: {authorization}")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing or invalid Authorization header. Use: Bearer <anything>")

    return "123"
