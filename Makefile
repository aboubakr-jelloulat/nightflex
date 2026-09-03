
COMPOSE	:= docker compose -f infrastructure/docker/docker-compose.yml 

all:
	$(COMPOSE) up -d --build

discovery:
	$(COMPOSE) --profile discovery-service up -d --build

torrent:
	$(COMPOSE) --profile torrent-service up -d --build

	docker compose down -v 2>/dev/null || true

	$(COMPOSE) down -v

clean:
	$(COMPOSE) down -v

restart: stop all
# 	docker system prune -af

# 	docker system prune -af --volumes

re: clean all

.PHONY: all discovery down clean re
