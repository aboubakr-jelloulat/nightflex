COMPOSE	:= docker compose -f infrastructure/docker/docker-compose.yml

all:
	$(COMPOSE) up -d --build

discovery:
	$(COMPOSE) --profile discovery-service up -d --build

frontend:
	$(COMPOSE) up -d --build frontend

frontend-stop:
	$(COMPOSE) stop frontend

down:
	$(COMPOSE) down -v

clean: down

re: clean all

.PHONY: all discovery frontend down clean re frontend-stop
