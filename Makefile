# Shortcuts for the project's build, quality gate, and tools. `make help` lists them.
# Variables: ROM=cartridge path, ARGS=extra arguments passed through, MSG=commit message.

PY      ?= python3
ROM     ?= roms/Dragon Ball Z - The Legacy of Goku II (USA).gba
ARGS    ?=
MSG     ?=

.DEFAULT_GOAL := help
.PHONY: help build configure rebuild clean check check-all test audit run \
        probe bench determinism hooks regress commit

help: ## list targets
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | \
	    awk -F':.*## ' '{printf "  \033[36m%-17s\033[0m %s\n", $$1, $$2}'

# ---- build ---------------------------------------------------------------
build: ## configure (once) and build log2v + probe
	@test -f third_party/mgba/CMakeLists.txt || git submodule update --init third_party/mgba
	@test -f build/build.ninja || cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release $(ARGS)
	cmake --build build --parallel

configure: ## re-run CMake configure (Release, Ninja)
	cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release $(ARGS)

rebuild: clean build ## wipe build/ and build again

clean: ## remove build/
	rm -rf build

# ---- quality gate --------------------------------------------------------
check: ## lint, static analysis, dead-code, hygiene on changed files
	$(PY) tools/check.py $(ARGS)

check-all: ## the same gate over the whole tree
	$(PY) tools/check.py --all $(ARGS)

test: build ## unit tests (no ROM needed)
	ctest --test-dir build --output-on-failure $(ARGS)

audit: ## terrain against the game's collision on every map of both ROMs (ARGS=--update accepts)
	$(PY) tools/terrain_audit.py $(ARGS)

hooks: ## run the hygiene check and `regress` before every commit
	git config core.hooksPath tools/hooks

regress: ## show which pictures of the game your changes alter (ARGS="--list")
	$(PY) tools/regress/regress.py --work $(ARGS)

# ---- play & diagnostics --------------------------------------------------
run: ## play the USA ROM (voxel view)
	@test -x build/log2v || { echo "build first: make build" >&2; exit 2; }
	./build/log2v --rom "$(ROM)" $(ARGS)

probe: ## headless probe capture into probe-out/ (ARGS="rom name frames")
	tools/scripts/probe.sh $(ARGS)

bench: ## frame-time benchmark over a walk loop (ARGS="state_dir [flags]")
	tools/scripts/bench.sh $(ARGS)

determinism: ## replay determinism gate (ARGS="state_dir [rom] [frames]")
	tools/scripts/determinism.sh $(ARGS)

# ---- commit --------------------------------------------------------------
commit: check ## run the gate, then commit everything (MSG="...")
	@test -n "$(MSG)" || { echo 'usage: make commit MSG="message"' >&2; exit 2; }
	git add -A
	git commit -m "$(MSG)"
