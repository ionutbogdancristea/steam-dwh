UV = docker run --rm -u "$$(id -u):$$(id -g)" -e UV_CACHE_DIR=/tmp/uv \
	-v "$(CURDIR)":/app -w /app ghcr.io/astral-sh/uv:python3.14-bookworm-slim uv

.PHONY: help init add build extract

help:     ## Show available commands
	@grep -E '^[a-z]+:.*##' makefile

init:     ## Create pyproject.toml
	$(UV) init --bare --name steam-dwh --python 3.14

add:      ## Add a library: make add pkg=requests
	$(UV) add --no-sync $(pkg)

build:    ## Build the image
	docker compose build

extract:  ## Run the extraction
	docker compose run --rm extract