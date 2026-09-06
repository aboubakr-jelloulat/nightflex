
COMPOSE	:= docker compose -f infrastructure/docker/docker-compose.yml
FRONTEND_COMPOSE	:= docker compose -f /workspaces/nightflex/infrastructure/docker/docker-compose.yml

all:
	$(COMPOSE) up -d --build

discovery:
	$(COMPOSE) --profile discovery-service up -d --build


frontend:
	$(FRONTEND_COMPOSE) up -d --build frontend

frontend-stop:
	$(FRONTEND_COMPOSE) stop frontend


auth:
	$(COMPOSE) up -d --build auth-db auth-service
	@for i in 1 2 3 4 5; do \
		curl -sf http://localhost:8002/health && exit 0; \
		sleep 1; \
	done; \

auth-stop:
	$(COMPOSE) stop auth-db auth-service


up: auth frontend

stop: frontend-stop auth-stop


auth-logs:
	$(COMPOSE) logs -f auth-service

down:
	$(COMPOSE) down -v

clean: down

re: clean all

.PHONY: all discovery auth auth-logs auth-down down clean re up frontend frontend-stop auth-stop stop

