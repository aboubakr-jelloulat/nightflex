FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \ 
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 


WORKDIR /app

RUN addgroup --system --gid 1001 nightflex && \
    adduser --system --uid 1001 --ingroup nightflex nightflex

COPY requirements.txt .


# remove pip after installing dependencies to reduce image size
RUN pip install --no-cache-dir -r requirements.txt && \
    rm -rf /usr/local/lib/python3.14/site-packages/pip \
           /usr/local/lib/python3.14/site-packages/pip-*.dist-info \
           /usr/local/bin/pip \
           /usr/local/bin/pip3 \
           /usr/local/bin/pip3.14


# copy the rest of the code owned by the nightflex user
COPY --chown=nightflex:nightflex . .

USER nightflex

HEALTHCHECK --interval=30s --timeout=3s --retries=3 CMD ["python", "-c", "import socket; socket.create_connection(('127.0.0.1', 8000), 2).close()"]

EXPOSE 8000

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
