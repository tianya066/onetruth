# ONE TRUTH - common tasks. Every target is also a plain command in the docs.
.PHONY: help install test demo agent trace secure eval status lint build docker clean

help:
	@echo "make install : editable install"
	@echo "make test    : unit tests"
	@echo "make demo    : init + run the built-in demo (defects expected)"
	@echo "make agent   : drive the flow without a model"
	@echo "make trace   : chain integrity check"
	@echo "make secure  : scan the intentionally insecure demo service"
	@echo "make eval    : self-check (docs / prompts / casegen / skills)"
	@echo "make status  : one-screen project status"
	@echo "make lint    : ruff check src tests"
	@echo "make build   : wheel + sdist"
	@echo "make docker  : build the image"
	@echo "make clean   : remove local state and build artifacts"

install:
	python -m pip install -e .

test:
	python -m unittest discover -s tests -v

demo:
	ott init demo
	ott run --demo --expect-fail
	ott report --print

agent:
	ott do "跑一次冒烟并给出结论" --demo --no-ai

trace:
	ott trace

secure:
	ott secure --demo

eval:
	ott eval

status:
	ott status

lint:
	python -m ruff check src tests

build:
	python -m pip install build
	python -m build

docker:
	docker build -t onetruth/ott:dev .

clean:
	rm -rf .onetruth dist build *.egg-info
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
