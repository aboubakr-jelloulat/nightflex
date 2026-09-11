FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN addgroup --system --gid 1001 gateway && \
    adduser --system --uid 1001 --gid 1001 gateway && \
    chown -R gateway:gateway /app

USER gateway

EXPOSE 8008

CMD ["uvicorn", "gateway:app", "--host", "0.0.0.0", "--port", "8008", "--reload"]