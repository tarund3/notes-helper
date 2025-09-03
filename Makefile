# Lecture Note Synthesizer Makefile
.PHONY: help install test lint format type-check clean docker-build docker-run demo

# Default target
help:
	@echo "Available commands:"
	@echo "  install      - Install dependencies"
	@echo "  test         - Run tests"
	@echo "  lint         - Run linting"
	@echo "  format       - Format code"
	@echo "  type-check   - Run type checking"
	@echo "  demo         - Run demo pipeline"
	@echo "  clean        - Clean generated files"
	@echo "  docker-build - Build Docker image"
	@echo "  docker-run   - Run with Docker Compose"
	@echo "  dev          - Run in development mode"

# Installation
install:
	pip install -r requirements.txt
	pip install pytest pytest-cov ruff mypy

# Testing
test:
	pytest tests/ -v --cov=backend --cov-report=html --cov-report=term

test-e2e:
	pytest tests/test_e2e.py -v

# Code quality
lint:
	ruff check backend/ frontend/ scripts/ tests/

format:
	ruff format backend/ frontend/ scripts/ tests/

type-check:
	mypy backend/ --ignore-missing-imports

# Demo
demo:
	python scripts/simple_demo.py

# Cleanup
clean:
	rm -rf demo_output/
	rm -rf backend/data/raw/*
	rm -rf backend/data/processed/*
	rm -rf backend/data/index/*
	rm -rf logs/
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete

# Docker
docker-build:
	docker build -t lecture-notes-synthesizer .

docker-run:
	docker-compose up --build

docker-dev:
	docker-compose -f docker-compose.yml -f docker-compose.dev.yml up --build

# Development
dev:
	@echo "Starting development environment..."
	@echo "Backend: http://localhost:8000"
	@echo "Frontend: http://localhost:8501"
	@echo "API Docs: http://localhost:8000/docs"
	cd backend && python app.py &
	cd frontend && streamlit run streamlit_app.py

# Pre-commit hook
pre-commit:
	@echo "Running pre-commit checks..."
	make lint
	make type-check
	make test
	@echo "All checks passed!"

# CI simulation
ci:
	@echo "Running CI pipeline..."
	make install
	make lint
	make type-check
	make test
	make test-e2e
	make demo
	@echo "CI pipeline completed successfully!"

# Production setup
prod-setup:
	@echo "Setting up production environment..."
	mkdir -p logs
	mkdir -p backend/data/raw
	mkdir -p backend/data/processed
	mkdir -p backend/data/index
	chmod 755 backend/data/raw
	chmod 755 backend/data/processed
	chmod 755 backend/data/index
	@echo "Production setup complete!"

# Health check
health:
	@echo "Checking system health..."
	@curl -f http://localhost:8000/health || echo "Backend not running"
	@curl -f http://localhost:8501 || echo "Frontend not running"
	@echo "Health check complete!"
