# Build the shared layer (pure fare modules + fogcommon) then the SAM app.
# Usage: make -C infra build   |   make -C infra deploy COMMIT=$(git rev-parse --short HEAD)
ROOT := $(abspath ..)
LAYER := $(ROOT)/.build/layer/python
FARE_MODULES := __init__.py alerts.py evidence.py timesem.py timeutil.py ladder.py polling.py serving_api.py replay_view.py
COMMIT ?= $(shell git -C $(ROOT) rev-parse --short HEAD 2>/dev/null || echo dev)

.PHONY: layer build deploy lint clean

layer:
	rm -rf $(ROOT)/.build/layer && mkdir -p $(LAYER)/fare $(LAYER)/fogcommon
	cd $(ROOT)/fare && cp $(FARE_MODULES) $(LAYER)/fare/
	# the FARE engine (fare/serving.py + its model code) is added here once G4/G5 pass
	cp $(ROOT)/services/common/fogcommon/*.py $(ROOT)/services/common/fogcommon/*.json $(LAYER)/fogcommon/

lint:
	cfn-lint template.yaml

build: layer lint
	sam build --template-file template.yaml --build-dir $(ROOT)/.aws-sam/build

deploy: build
	sam deploy --template-file $(ROOT)/.aws-sam/build/template.yaml --config-file $(ROOT)/infra/samconfig.toml \
	  --parameter-overrides DeployCommit=$(COMMIT) $(PARAMS)

clean:
	rm -rf $(ROOT)/.build $(ROOT)/.aws-sam
