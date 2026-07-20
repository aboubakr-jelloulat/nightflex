
COMPOSE	:= docker compose -f infrastructure/docker/docker-compose.yml 

all:
	$(COMPOSE) up -d --build

discovery:
	$(COMPOSE) --profile discovery-service up -d --build

torrent:
	$(COMPOSE) --profile discovery-service up -d --build

down:
	$(COMPOSE) down -v

clean: down
	# docker system prune -af
# 	docker system prune -af --volumes

re: clean all

.PHONY: all discovery down clean re
