# The Sheeternetes catalog for Cozystack: one repository, one OCI artifact.

COZYPKG ?= $(shell command -v cozypkg || echo /tmp/cozypkg)
REGISTRY ?= ghcr.io/sncfoundation/sheeternetes
TAG      ?= dev

.PHONY: help check validate gen search push

help:
	@echo "  make check      all catalog checks (including mutations)"
	@echo "  make validate   the standard Cozystack validator"
	@echo "  make gen        regenerate the catalog descriptions from the chart schemas"
	@echo "  make search     the meta-index as cozypkg sees it"
	@echo "  make push       push the catalog to OCI (REGISTRY=, TAG=)"

check:
	@COZYPKG=$(COZYPKG) python3 tools/check.py

# --helm-lint stays off: helm 4 treats the icon path /logos/<name>.svg as an
# error, although it is Cozystack's own convention for catalog charts.
validate:
	@$(COZYPKG) validate repos/sheeternetes

gen:
	@python3 tools/gen-appdefs.py repos/sheeternetes/packages/system/sheeternetes-rd

search:
	@$(COZYPKG) search --index index

push:
	@$(COZYPKG) push oci://$(REGISTRY)/catalog:$(TAG) --path repos/sheeternetes
