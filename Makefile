
COMPOSE	:= docker compose -f infrastructure/docker/docker-compose.yml 

all:
	$(COMPOSE) up -d --build

discovery:
	$(COMPOSE) --profile discovery-service up -d --build


# build & start auth-db & auth-service, retries /health up to 5 times till the service responds
auth:
	$(COMPOSE) up -d --build auth-db auth-service
	@for i in 1 2 3 4 5; do \
		curl -sf http://localhost:8002/health && exit 0; \
		sleep 1; \
	done; \

# build & start frontend (requires auth-service to be running)
frontend:
	$(COMPOSE) up -d --build frontend

# stream auth-service live logs
auth-logs:
	$(COMPOSE) logs -f auth-service

# stop
auth-down:
	$(COMPOSE) stop auth-db auth-service

down:
	$(COMPOSE) down -v

clean: down
	# docker system prune -af
# 	docker system prune -af --volumes

re: clean all

.PHONY: all discovery down clean re auth auth-logs auth-down frontend

