import subprocess

import uvicorn

if __name__ == "__main__":
    subprocess.run(["alembic", "upgrade", "head"], check=True)
    uvicorn.run("src.main:app", host="0.0.0.0", port=8003, reload=False, server_header=False)
