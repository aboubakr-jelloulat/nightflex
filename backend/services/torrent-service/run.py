import os
import uvicorn

# os.environ['POSTGRES_USER'] = 'nightflex'
# os.environ['POSTGRES_PASSWORD'] = 'SQL1337'
# os.environ['POSTGRES_DB'] = 'nightflex_torrent'
# os.environ['POSTGRES_HOST'] = 'localhost'
# os.environ['POSTGRES_PORT'] = '5432'
# os.environ['DOWNLOAD_PATH'] = '/tmp/nightflex/movies'


if __name__ == "__main__":
    uvicorn.run("src.main:app", host="0.0.0.0", port=8001, reload=True)
