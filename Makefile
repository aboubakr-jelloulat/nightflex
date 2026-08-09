
COMPOSE	:= docker compose -f infrastructure/docker/docker-compose.yml 

all:
	$(COMPOSE) up -d --build

discovery:
	$(COMPOSE) --profile discovery-service up -d --build

auth:
	$(COMPOSE) up -d --build postgres auth-service
	@echo "Waiting for auth-service to be healthy..."
	@sleep 2
	curl -f http://localhost:8001/health || (echo "auth-service health check failed" && exit 1)

auth-logs:
	$(COMPOSE) logs -f auth-service

auth-down:
	$(COMPOSE) stop postgres auth-service

down:
	$(COMPOSE) down -v

clean: down
	# docker system prune -af
# 	docker system prune -af --volumes

re: clean all

.PHONY: all discovery down clean re auth auth-logs auth-down

