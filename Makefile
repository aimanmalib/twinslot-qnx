# SPDX-License-Identifier: Apache-2.0
# twinslot-qnx build.
#   make host   portable core + C test drivers with the host compiler (gcc)
#   make qnx    the same, built natively on a QNX 8.0 target with its clang
#   make check  host build + the Python unittest suite
#   make host-sabotage  test-only ts-run whose writes are NOT crash-safe
#   make clean
#
# Crypto comes from the platform OpenSSL 3 libcrypto (Ed25519 + SHA-256 via EVP).
# CRYPTO=monocypher is the second path for a target whose OpenSSL lacks Ed25519:
# scripts/fetch-monocypher.sh downloads Monocypher 4.0.2 into build/third_party/,
# checks every file against third_party/VERSIONS and stops on any mismatch.
# Nothing from Monocypher is committed. See docs/decisions/0002.

HOST_CC ?= gcc
QNX_CC  ?= clang
CRYPTO  ?= openssl

JSMN := third_party/vendor/jsmn
MONO := build/third_party/monocypher

# libcrypto flags: pkg-config when present, plain -lcrypto otherwise (QNX target).
SSL_CFLAGS := $(shell pkg-config --cflags libcrypto 2>/dev/null)
SSL_LIBS   := $(shell pkg-config --libs libcrypto 2>/dev/null)
ifeq ($(strip $(SSL_LIBS)),)
SSL_LIBS   := -lcrypto
endif

# Own code: strict C11. Fetched code: built as shipped, without -Werror.
OWN_CFLAGS    := -std=c11 -D_POSIX_C_SOURCE=200809L -Wall -Wextra -Werror -O2 \
                 -Iinclude -I$(JSMN) $(SSL_CFLAGS)
VENDOR_CFLAGS := -std=c99 -O2 -I$(MONO)

ifeq ($(CRYPTO),openssl)
SUFFIX     :=
VENDOR_SRC :=
MONO_DEP   :=
else ifeq ($(CRYPTO),monocypher)
SUFFIX     := -monocypher
VENDOR_SRC := $(MONO)/monocypher.c $(MONO)/monocypher-ed25519.c
MONO_DEP   := $(MONO)/.verified
OWN_CFLAGS += -DTS_CRYPTO_MONOCYPHER -I$(MONO)
else
$(error CRYPTO must be openssl or monocypher)
endif

CORE_SRC := $(wildcard src/core/*.c)
TEST_SRC := $(wildcard tests/c/*.c)
TOOL_SRC := $(wildcard tools/*.c)
RUN_SRC  := $(wildcard src/host/*.c)
HEADERS  := $(wildcard include/twinslot/*.h)

.PHONY: all host host-sabotage qnx check clean

all: host

# The fetch script writes .verified only after every checksum matched.
$(MONO)/.verified: third_party/VERSIONS scripts/fetch-monocypher.sh
	bash scripts/fetch-monocypher.sh $(MONO)

$(VENDOR_SRC): $(MONO_DEP)

# $(1) = build dir, $(2) = compiler
define build_rules
$(1)/obj/%.o: src/core/%.c $$(HEADERS) $$(MONO_DEP)
	@mkdir -p $$(dir $$@)
	$(2) $$(OWN_CFLAGS) -c $$< -o $$@

$(1)/vendor/%.o: $(MONO)/%.c $$(MONO_DEP)
	@mkdir -p $$(dir $$@)
	$(2) $$(VENDOR_CFLAGS) -c $$< -o $$@

$(1)/libtwinslot.a: $$(patsubst src/core/%.c,$(1)/obj/%.o,$$(CORE_SRC)) \
                    $$(patsubst $(MONO)/%.c,$(1)/vendor/%.o,$$(VENDOR_SRC))
	ar rcs $$@ $$^

$(1)/tests/%: tests/c/%.c $(1)/libtwinslot.a $$(HEADERS)
	@mkdir -p $$(dir $$@)
	$(2) $$(OWN_CFLAGS) $$< $(1)/libtwinslot.a $$(SSL_LIBS) -o $$@

$(1)/bin/%: tools/%.c $(1)/libtwinslot.a $$(HEADERS)
	@mkdir -p $$(dir $$@)
	$(2) $$(OWN_CFLAGS) $$< $(1)/libtwinslot.a $$(SSL_LIBS) -o $$@

$(1)/bin/%: src/host/%.c $(1)/libtwinslot.a $$(HEADERS)
	@mkdir -p $$(dir $$@)
	$(2) $$(OWN_CFLAGS) $$< $(1)/libtwinslot.a $$(SSL_LIBS) -o $$@
endef

$(eval $(call build_rules,build/host$(SUFFIX),$(HOST_CC)))
$(eval $(call build_rules,build/qnx$(SUFFIX),$(QNX_CC)))
# Test-only sabotage build: state and journal overwritten in place instead of
# replaced whole (src/core/util.c). tests/test_crashcut.py proves the crash-cut
# check catches it. Never shipped.
$(eval $(call build_rules,build/host-sabotage$(SUFFIX),$(HOST_CC) -DTS_TEST_SABOTAGE_DIRECT_WRITE))

host: build/host$(SUFFIX)/libtwinslot.a $(patsubst tests/c/%.c,build/host$(SUFFIX)/tests/%,$(TEST_SRC)) \
	$(patsubst tools/%.c,build/host$(SUFFIX)/bin/%,$(TOOL_SRC)) \
	$(patsubst src/host/%.c,build/host$(SUFFIX)/bin/%,$(RUN_SRC))

host-sabotage: build/host-sabotage$(SUFFIX)/bin/ts-run

qnx:
	@test "$$(uname -s)" = QNX || { echo "make qnx runs natively on a QNX 8.0 target; use 'make host' here" >&2; exit 2; }
	$(MAKE) build/qnx$(SUFFIX)/libtwinslot.a $(patsubst tests/c/%.c,build/qnx$(SUFFIX)/tests/%,$(TEST_SRC)) \
	$(patsubst tools/%.c,build/qnx$(SUFFIX)/bin/%,$(TOOL_SRC))

check: host
	python3 -m unittest discover -s tests -t .

clean:
	rm -rf build
