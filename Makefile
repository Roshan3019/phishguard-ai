.PHONY: help seed train test run up down logs logs-trainer rebuild clean demo score score-email

help:
	@echo ""
	@echo "  STACK MANAGEMENT"
	@echo "  ================"
	@echo "  make up           - bring up the local stack (postgres, redis, api, dashboard)"
	@echo "  make down         - tear it down (keeps volumes)"
	@echo "  make rebuild      - rebuild all images from scratch (no cache)"
	@echo "  make clean        - tear it down AND delete volumes (nuclear)"
	@echo "  make logs         - tail api-gateway logs"
	@echo "  make logs-trainer - tail trainer logs"
	@echo ""
	@echo "  ML PIPELINE"
	@echo "  ============"
	@echo "  make seed         - generate seed datasets only"
	@echo "  make train        - generate seed + train both URL and email models"
	@echo "  make test         - run API tests"
	@echo ""
	@echo "  LIVE TESTING (API at http://localhost:8000)"
	@echo "  ============================================"
	@echo "  make demo                          - score the sample phishing URL (pretty)"
	@echo "  make score URL='https://x'         - score ANY URL you pass"
	@echo "  make score-email SUBJECT='..' SENDER='..' BODY='..'"
	@echo "  ./scripts/live_test.sh URL         - interactive pretty test"
	@echo ""

up:
	docker compose up -d --build
	@echo ""
	@echo "API:        http://localhost:8000"
	@echo "Dashboard:  http://localhost:5173"
	@echo "Postgres:   localhost:5432 (phish/phish)"

rebuild:
	docker compose build --no-cache
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f api-gateway

logs-trainer:
	docker compose logs -f trainer

seed:
	docker compose exec trainer python scripts/seed_data.py
	docker compose exec trainer python scripts/seed_emails.py

train:
	docker compose exec trainer python scripts/seed_data.py
	docker compose exec trainer python scripts/train_url_model.py
	docker compose exec trainer python scripts/seed_emails.py
	docker compose exec trainer python scripts/train_email_model.py
	@echo ""
	@echo "Restarting api-gateway to pick up the freshly trained models..."
	docker compose restart api-gateway
	@echo ""
	@echo "Models trained. Try:"
	@echo "  make score URL='http://paypal-secure-login-verify.tk/account'"

test:
	docker compose exec api-gateway pytest -v

demo:
	@echo "Scoring a sample phishing URL..."
	@curl -s -X POST http://localhost:8000/v1/check/url \
	  -H 'X-API-Key: pdsk_demo' \
	  -H 'Content-Type: application/json' \
	  -d '{"url":"http://paypal-secure-login-verify.tk/account"}' | python3 -m json.tool

# Score any URL you want:
#   make score URL='https://github.com/anthropics'
score:
	@if [ -z "$(URL)" ]; then \
	  echo "Usage: make score URL='https://example.com'"; \
	  exit 1; \
	fi
	@echo "→ Scoring $(URL)"
	@curl -s -X POST http://localhost:8000/v1/check/url \
	  -H 'X-API-Key: pdsk_demo' \
	  -H 'Content-Type: application/json' \
	  -d "{\"url\": \"$(URL)\"}" | python3 -m json.tool

# Score an email:
#   make score-email SUBJECT='Urgent' SENDER='a@b.com' BODY='click http://x.tk'
score-email:
	@curl -s -X POST http://localhost:8000/v1/check/email \
	  -H 'X-API-Key: pdsk_demo' \
	  -H 'Content-Type: application/json' \
	  -d "{\"subject\": \"$(SUBJECT)\", \"sender\": \"$(SENDER)\", \"body\": \"$(BODY)\"}" | python3 -m json.tool

clean:
	docker compose down -v
	@echo "All containers + volumes removed."
