PY ?= $(shell [ -x .venv/bin/python ] && echo .venv/bin/python || echo python3)

.PHONY: help up down logs ps psql shell test lint fmt eval routing routing-llm data chat install clean

help:
	@grep -E '^[a-z-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-10s\033[0m %s\n",$$1,$$2}'

up:      ## Khoi dong toan bo stack
	@test -f .env || cp .env.example .env
	docker compose up -d --build
	@echo "API: http://localhost:8000/health"

down:    ## Dung stack (giu du lieu)
	docker compose down

clean:   ## Dung stack VA xoa du lieu (dung de thu tu may sach - sp-11)
	docker compose down -v

logs:    ## Xem log
	docker compose logs -f --tail=100

ps:      ## Trang thai service
	docker compose ps

psql:    ## Mo psql
	docker compose exec postgres psql -U $${POSTGRES_USER:-advisor} -d $${POSTGRES_DB:-advisor}

shell:   ## Shell trong container api
	docker compose exec api bash

test:    ## Chay test
	PYTHONPATH=src LANGGRAPH_STRICT_MSGPACK=true $(PY) -m unittest discover -s tests

lint:    ## Kiem tra code
	ruff check src tests evals

fmt:     ## Format
	ruff format src tests evals

eval:    ## Chay eval truy hoi tai lieu
	PYTHONPATH=src python3 -m evals.run

routing: ## Do do chinh xac chon cong cu (bo luat - khong can API key)
	PYTHONPATH=src $(PY) -m evals.run_routing

routing-llm: ## So bo luat vs router LLM (CAN API key; co cache)
	PYTHONPATH=src $(PY) -m evals.run_routing --routers rule-based,llm --label routing-llm

data:    ## Sinh lai catalog va tai lieu
	python3 scripts/gen_catalog.py
	python3 scripts/gen_manuals.py
	PYTHONPATH=src python3 scripts/build_evalset.py

chat:    ## Chay thu agent (them "ARGS=--fake" de khong can API key)
	$(PY) scripts/chat.py $(ARGS)

install: ## Tao .venv va cai phu thuoc
	python3 -m venv .venv
	.venv/bin/pip install -q -e ".[agent,dev]"
	@echo "Xong. Chay: make data && make test"
