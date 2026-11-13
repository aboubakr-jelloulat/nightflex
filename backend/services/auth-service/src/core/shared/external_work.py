import asyncio
from contextlib import asynccontextmanager

_slots = asyncio.Semaphore(10)


@asynccontextmanager
async def external_work(seconds):
    if _slots.locked():
        raise OSError("External request capacity reached")
    async with _slots:
        async with asyncio.timeout(seconds):
            yield
