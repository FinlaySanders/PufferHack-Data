# make           the tracker: build/phtrack and build/libtracker.so (gcc, libbz2, zlib)
# make test      the tests (pytest)
# make check     the accuracy table in docs/validation.md against the fixture games, and the README's status table
#                against docs/status.json
# make asan      phtrack under AddressSanitizer and UBSan over every fixture game, in every mode
# make gen       every generated file that needs no NetHack source (nethack/README.md has the rest)
# make ci        what CI runs: gen and no difference, test, asan, check, and the analyses on the fixture games
# make engine    engine/build_ckpts, against the built PufferHack checkout PUFFERHACK (local.env or the environment)
# make track     track every game bundle under PHDATA (track.py)
# make results   every measured number from the tracked games under PHDATA: the second row of docs/validation.md's
#                accuracy table and analysis/results/
-include local.env
PY ?= python3
SRC := $(wildcard tracker/src/*.c)
LIB_SRC := $(filter-out tracker/src/phtrack.c,$(SRC))
DEPS := $(SRC) $(wildcard tracker/src/*.h tracker/tables/*)
CFLAGS := -O2 -Wall -Wno-unused-function -Itracker/tables
LIBS := -lbz2 -lz -lm

all: build/phtrack build/libtracker.so

build/phtrack: $(DEPS)
	@mkdir -p build
	$(CC) $(CFLAGS) $(SRC) -o $@ $(LIBS)

build/libtracker.so: $(DEPS)
	@mkdir -p build
	$(CC) $(CFLAGS) -shared -fPIC $(LIB_SRC) -Wl,--no-undefined -o $@ $(LIBS)

build/asan/phtrack: $(DEPS)
	@mkdir -p build/asan
	$(CC) -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all -Itracker/tables $(SRC) -o $@ $(LIBS)

test: all
	$(PY) -m pytest -q tests

check: all
	$(PY) check.py
	$(PY) scoreboard.py --check

asan: build/asan/phtrack
	@for g in fixtures/*/*/*/; do \
	  build/asan/phtrack $$g build/asan/t.jsonl.gz asan > /dev/null && build/asan/phtrack $$g --check > /dev/null && \
	  build/asan/phtrack $$g --messages > /dev/null && echo "ok $$g" || exit 1; done

gen:
	$(PY) nethack/tools/build_catalog.py
	$(PY) nethack/tools/build_joins.py
	$(PY) tracker/gen_tables.py
	$(PY) tracker/gen_rx.py
	$(PY) nethack/tools/render_appendix.py > docs/catalogue.md
	$(PY) nethack/tools/render_props.py > docs/properties.md

analyses: all
	rm -rf build/ph && mkdir -p build/ph/data && ln -s $(CURDIR)/fixtures build/ph/data/games
	PHDATA=build/ph $(PY) track.py 2
	PHDATA=build/ph $(PY) analysis/kits.py > /dev/null
	PHDATA=build/ph $(PY) analysis/routes.py castle > /dev/null
	PHDATA=build/ph $(PY) analysis/validate_routes.py castle 10 > /dev/null

ci: gen
	git diff --exit-code
	$(MAKE) test asan check analyses

track: all
	$(PY) track.py

results: all
	$(PY) check.py --full "$(or $(PHDATA),.)/data/games/*/*/*"
	$(PY) check.py --write
	$(PY) analysis/kits.py --out analysis/results/kits.md
	$(PY) analysis/kits.py --per-player --out analysis/results/kits_per_player.md
	$(PY) analysis/routes.py castle --out analysis/results/routes_castle.md
	$(PY) analysis/routes.py castle --per-player --out analysis/results/routes_castle_per_player.md
	$(PY) analysis/validate_routes.py castle 300 --out analysis/results/validation_castle.md

engine: engine/build_ckpts

engine/build_ckpts: engine/build_ckpts.c
	@test -n "$(PUFFERHACK)" || { echo "make engine: set PUFFERHACK (local.env or the environment) to a built PufferHack checkout"; exit 2; }
	gcc -O2 engine/build_ckpts.c -I$(PUFFERHACK)/include -L$(PUFFERHACK)/build -lpufferhack -Wl,-rpath,$(PUFFERHACK)/build -o $@

clean:
	rm -rf build

.PHONY: all test check asan gen analyses ci track results engine clean
