COMPOSE	:= docker compose -f infrastructure/docker/docker-compose.yml
SETUP_PATH := scripts/setup-download-path.sh

setup-path:
	$(SETUP_PATH)

all: setup-path
	$(COMPOSE) up -d --build

discovery: setup-path
	$(COMPOSE) --profile discovery-service up -d --build

torrent: setup-path
	$(COMPOSE) --profile torrent-service up -d --build

stop:
	$(COMPOSE) down

clean:
	$(COMPOSE) down -v

restart: stop all

re: clean all

.PHONY: all setup-path discovery torrent stop clean restart re
