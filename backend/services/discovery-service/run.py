import uvicorn

if __name__ == "__main__":
    uvicorn.run("src.main:app", host="0.0.0.0", port=8000, reload=False, server_header=False)

# no-server-header = don't send the server header (uvicorn and Python version) in the response
