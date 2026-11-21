.PHONY: help up down logs ps psql shell test lint fmt eval clean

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
	PYTHONPATH=src python3 -m unittest discover -s tests

lint:    ## Kiem tra code
	ruff check src tests evals

fmt:     ## Format
	ruff format src tests evals

eval:    ## Chay eval suite (sp-04 tro di)
	docker compose exec api python -m evals.run
