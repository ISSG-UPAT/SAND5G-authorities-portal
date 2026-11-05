IMAGE ?= authorities-portal
TAG ?= latest
PYTHON ?= python
PYTEST ?= pytest

.PHONY: build up down logs lint test check

build:
	docker build -t $(IMAGE):$(TAG) .

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f authorities-portal

lint:
	$(PYTHON) -m compileall src

test:
	$(PYTEST) src/authorities_portal/tests

check: lint test
