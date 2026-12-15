METAL_DEPLOYMENT_BASE_VERSION := latest
DOCKER_TTY_FLAGS := $(if $(CI),,-it)

.PHONY: test-local
test-local:
	docker pull ghcr.io/metal-stack/metal-deployment-base:latest
	docker run --rm $(DOCKER_TTY_FLAGS) -v $(PWD):/work -w /work ghcr.io/metal-stack/metal-deployment-base:latest make test

.PHONY: deps
deps:
	python3 -m pip install --upgrade pip
	python3 -m pip install mock metal_python metal-stack-api antsibull-docs-parser==1.2.3

.PHONY: test
test: deps
	./test.sh
	@before=$$(mktemp -d) && cp -r docs/. $$before && python3 docs/gen_docs.py > /dev/null && \
	if ! diff -r $$before docs; then echo "docs are outdated, run 'make docs' and commit the changes"; exit 1; fi

.PHONY: run-test-example
run-test-example:
	docker run --rm $(DOCKER_TTY_FLAGS) \
		-v $(PWD):/metal-modules:ro \
		-w /metal-modules \
		--network host \
		ghcr.io/metal-stack/metal-deployment-base:$(METAL_DEPLOYMENT_BASE_VERSION) /bin/bash -ce \
		  "ansible-galaxy install --ignore-errors -r example-requirements.yaml && ansible-playbook example.yaml -v"

.PHONY: run-v2-test-example
run-v2-test-example:
	docker build -f Dockerfile.test --build-arg METAL_DEPLOYMENT_BASE_VERSION=$(METAL_DEPLOYMENT_BASE_VERSION) -t metal-ansible-modules .
	docker run --rm $(DOCKER_TTY_FLAGS) \
		-e METAL_APIV2_TOKEN=$(shell kubectl --context kind-metal-control-plane get secret -n metal-control-plane metal-apiserver-admin-token -o jsonpath='{.data.admin_editor_token}' | base64 -d) \
		-v $(PWD):/metal-modules:ro \
		-w /metal-modules \
		--network host \
		metal-ansible-modules /bin/bash -ce \
		  "ansible-playbook example_v2.yaml -vvv"

.PHONY: docs
docs:
	docker run --rm $(DOCKER_TTY_FLAGS) -v $(PWD):/work -w /work ghcr.io/metal-stack/metal-deployment-base:$(METAL_DEPLOYMENT_BASE_VERSION) make deps gen-docs

.PHONY: gen-docs
gen-docs:
	python3 docs/gen_docs.py

.PHONY: test-base
test-base:
	docker build -f Dockerfile.test --build-arg METAL_DEPLOYMENT_BASE_VERSION=$(METAL_DEPLOYMENT_BASE_VERSION) -t metal-ansible-modules .
