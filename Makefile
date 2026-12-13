.PHONY: build
build:
	@bazel build //...

.PHONY: test
test:
	@./test.sh

.PHONY: clean
clean:
	@bazel clean

default: build
