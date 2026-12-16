.PHONY: web dist test lint

# Build the web UI into vibedapps/web/static (needs Node.js)
web:
	cd web && npm ci && npm run build

# Wheel + sdist with the built UI included
dist: web
	rm -rf build dist
	python -m build

test:
	pytest -q

lint:
	ruff check vibedapps tests
