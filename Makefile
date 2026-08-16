
COMPOSE	:= docker compose -f infrastructure/docker/docker-compose.yml 

all:
	$(COMPOSE) up -d --build

discovery:
	$(COMPOSE) --profile discovery-service up -d --build


# build & start postgres & auth-service, retries /health up to 5 times till the service responds
auth:
	$(COMPOSE) up -d --build postgres auth-service
	@for i in 1 2 3 4 5; do \
		curl -sf http://localhost:8002/health && exit 0; \
		sleep 1; \
	done; \

# stream auth-service live logs
auth-logs:
	$(COMPOSE) logs -f auth-service

# stop
auth-down:
	$(COMPOSE) stop postgres auth-service

down:
	$(COMPOSE) down -v

clean: down
	# docker system prune -af
# 	docker system prune -af --volumes

re: clean all

.PHONY: all discovery down clean re auth auth-logs auth-down

