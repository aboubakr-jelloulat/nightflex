COMPOSE := docker compose -f infrastructure/docker/docker-compose.yml -f infrastructure/docker/docker-compose.monitoring.yml
# Include local Docker settings when present (explicit -f disables automatic overrides).
COMPOSE += $(foreach file,$(wildcard infrastructure/docker/docker-compose.override.yml),-f $(file))
SETUP_PATH := scripts/setup-download-path.sh



all: clean-auth-cache setup-path
	$(COMPOSE) up -d --build

# setup-path:
# 	$(SETUP_PATH)

discovery: setup-path
	$(COMPOSE) --profile discovery-service up -d --build

torrent: setup-path
	$(COMPOSE) --profile torrent-service up -d --build

auth: clean-auth-cache
	$(COMPOSE) up -d --build traefik auth-db auth-service frontend

# Remove local Python bytecode
clean-auth-cache:
	find backend/services/auth-service -type d -name __pycache__ -prune -exec rm -rf -- {} +
	find backend/services/auth-service -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete

stop:
	$(COMPOSE) down

clean:
	$(COMPOSE) down -v

restart: stop all

re: clean all

.PHONY: all setup-path discovery torrent auth clean-auth-cache stop clean restart re
