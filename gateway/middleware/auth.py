from fastapi import Header


async def get_current_user(authorization: str = Header(...)) -> str:
    return "Amine dir khdemtak hahahahahaahahahahahah"

