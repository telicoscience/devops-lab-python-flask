VERCEL_PROJECT = rest-api-flask 

test: 
	@python -m flake8 application tests scripts *.py
	@python -m pytest -q tests
compose: 
	@docker compose build 
	@docker compose up
heroku: 
	@heroku container:push -a $(APP) web
	@heroku container:release -a $(APP) web
vercel:
	@echo "Iniciando deploy na Vercel..."
	vercel --prod