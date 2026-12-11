# SPDX-License-Identifier: Apache-2.0
# twinslot-qnx build.
#   make host   portable core + C test drivers with the host compiler (gcc)
#   make qnx    the same, built natively on a QNX 8.0 target with its clang
#   make check  host build + the Python unittest suite
#   make clean

HOST_CC ?= gcc
QNX_CC  ?= clang

MONO := third_party/vendor/monocypher
JSMN := third_party/vendor/jsmn

# Own code: strict C11. Vendored code: built as shipped, without -Werror.
OWN_CFLAGS    := -std=c11 -D_POSIX_C_SOURCE=200809L -Wall -Wextra -Werror -O2 \
                 -Iinclude -I$(MONO) -I$(JSMN)
VENDOR_CFLAGS := -std=c99 -O2 -I$(MONO)

CORE_SRC   := $(wildcard src/core/*.c)
VENDOR_SRC := $(MONO)/monocypher.c $(MONO)/monocypher-ed25519.c
TEST_SRC   := $(wildcard tests/c/*.c)
HEADERS    := $(wildcard include/twinslot/*.h)

.PHONY: all host qnx check clean

all: host

# $(1) = build dir, $(2) = compiler
define build_rules
$(1)/obj/%.o: src/core/%.c $$(HEADERS)
	@mkdir -p $$(dir $$@)
	$(2) $$(OWN_CFLAGS) -c $$< -o $$@

$(1)/vendor/%.o: $(MONO)/%.c
	@mkdir -p $$(dir $$@)
	$(2) $$(VENDOR_CFLAGS) -c $$< -o $$@

$(1)/libtwinslot.a: $$(patsubst src/core/%.c,$(1)/obj/%.o,$$(CORE_SRC)) \
                    $$(patsubst $(MONO)/%.c,$(1)/vendor/%.o,$$(VENDOR_SRC))
	ar rcs $$@ $$^

$(1)/tests/%: tests/c/%.c $(1)/libtwinslot.a $$(HEADERS)
	@mkdir -p $$(dir $$@)
	$(2) $$(OWN_CFLAGS) $$< $(1)/libtwinslot.a -o $$@
endef

$(eval $(call build_rules,build/host,$(HOST_CC)))
$(eval $(call build_rules,build/qnx,$(QNX_CC)))

host: build/host/libtwinslot.a $(patsubst tests/c/%.c,build/host/tests/%,$(TEST_SRC))

qnx:
	@test "$$(uname -s)" = QNX || { echo "make qnx runs natively on a QNX 8.0 target; use 'make host' here" >&2; exit 2; }
	$(MAKE) build/qnx/libtwinslot.a $(patsubst tests/c/%.c,build/qnx/tests/%,$(TEST_SRC))

check: host
	python3 -m unittest discover -s tests -t .

clean:
	rm -rf build
