# Tests/Core: UE-free unit tests for Source/DragonFlight/{Public,Private}/Core, run on the dev Mac
# (which cannot run UE). No downloads: dtest.h is the framework.
#
#   make -C Tests/Core              build every core source and every test_*.cpp, run them all
#   make -C Tests/Core test_json    build and run one test binary (test_json.cpp)
#   ./Tests/Core/build/test_json "parse"   run only cases whose name contains "parse"
#   make -C Tests/Core clean
#
# Each Private/Core/*.cpp compiles on its own (a broken one is reported and left out of the
# archive, so unrelated tests still run). Each test_*.cpp becomes its own binary linked against
# that archive: a test whose code is not written yet fails to link alone, not the whole run.
#
# Flags mirror what UE enforces on this code (-fno-exceptions, -Wshadow, -Wundef as errors),
# so code that passes here does not break the blind UE compile on the mini.

CXX      ?= clang++
ROOT     := $(abspath ../..)
CORE_SRC := $(ROOT)/Source/DragonFlight/Private/Core
CORE_INC := $(ROOT)/Source/DragonFlight/Public
BUILD    := build
CXXFLAGS := -std=c++17 -O1 -g -Wall -Wextra -Wshadow -Wundef -Werror -fno-exceptions -fno-rtti \
            -I$(CORE_INC) -I. -DDF_REPO_ROOT=\"$(ROOT)\"

CORE_CPP := $(wildcard $(CORE_SRC)/*.cpp)
TESTS    := $(basename $(notdir $(wildcard test_*.cpp)))

.PHONY: all clean core $(TESTS)

all:
	@mkdir -p $(BUILD)/core
	@fail=0; ok=0; objs=""; \
	for src in $(CORE_CPP); do \
		obj=$(BUILD)/core/$$(basename $$src .cpp).o; \
		if [ ! -f $$obj ] || [ $$src -nt $$obj ] || [ -n "$$(find $(CORE_INC)/Core -newer $$obj -name '*.h' 2>/dev/null)" ]; then \
			if ! $(CXX) $(CXXFLAGS) -c $$src -o $$obj; then echo "COMPILE FAIL: $$src"; rm -f $$obj; fail=1; continue; fi; \
		fi; \
		objs="$$objs $$obj"; \
	done; \
	rm -f $(BUILD)/libcore.a; lib=""; if [ -n "$$objs" ]; then ar rcs $(BUILD)/libcore.a $$objs && lib=$(BUILD)/libcore.a; fi; \
	for t in $(TESTS); do \
		if ! $(CXX) $(CXXFLAGS) $$t.cpp dtest_main.cpp $$lib -o $(BUILD)/$$t 2> $(BUILD)/$$t.err; then \
			echo "BUILD FAIL: $$t"; sed -n 1,25p $(BUILD)/$$t.err; fail=1; continue; fi; \
		printf "%-24s " $$t; if ./$(BUILD)/$$t; then ok=$$((ok+1)); else fail=1; fi; \
	done; \
	echo "----"; if [ $$fail = 0 ]; then echo "Tests/Core: ALL PASS ($$ok binaries)"; else echo "Tests/Core: FAILURES"; exit 1; fi

$(TESTS):
	@$(MAKE) --no-print-directory all TESTS=$@

clean:
	rm -rf $(BUILD)
