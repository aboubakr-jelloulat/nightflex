COMPOSE	:= docker compose -f infrastructure/docker/docker-compose.yml
SETUP_PATH := scripts/setup-download-path.sh



all: setup-path
	$(COMPOSE) up -d --build

# setup-path:
# 	$(SETUP_PATH)

discovery: setup-path
	$(COMPOSE) --profile discovery-service up -d --build

torrent: setup-path
	$(COMPOSE) --profile torrent-service up -d --build

auth:
	$(COMPOSE) up -d --build traefik auth-db auth-service frontend

stop:
	$(COMPOSE) down

clean:
	$(COMPOSE) down -v

restart: stop all

re: clean all

.PHONY: all setup-path discovery torrent auth stop clean restart re
