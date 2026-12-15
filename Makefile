# SPDX-License-Identifier: Apache-2.0
# twinslot-qnx build.
#   make host   portable core + C test drivers with the host compiler (gcc)
#   make qnx    the same, built natively on a QNX 8.0 target with its clang
#   make check  host build + the Python unittest suite + the gallery checks (docs/decisions/0017)
#   make qnx-syntax  compile-check src/qnx/ on the host against tests/qnx_shim
#               (our own C mistakes only; the real API is checked by make qnx)
#   make host-sabotage  test-only ts-run whose writes are NOT crash-safe
#   make host-sabotage-length  test-only ts-verify that ignores bytes past the signed length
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
QNX_SRC  := $(wildcard src/qnx/*.c)
QNX_BIN  := $(patsubst src/qnx/%.c,build/qnx$(SUFFIX)/bin/%,$(filter src/qnx/ts-%.c,$(QNX_SRC)))
HEADERS  := $(wildcard include/twinslot/*.h)

.PHONY: all host host-sabotage host-sabotage-length qnx qnx-syntax check clean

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

# Test-only sabotage build: the image length check is skipped (src/core/verify.c).
# tests/test_attacker.py proves the attacker corpus catches it. Never shipped.
$(eval $(call build_rules,build/host-sabotage-length$(SUFFIX),$(HOST_CC) -DTS_TEST_SABOTAGE_SKIP_LENGTH))

host-sabotage-length: build/host-sabotage-length$(SUFFIX)/bin/ts-verify

# QNX process layer (src/qnx/, docs/decisions/0005): every ts-*.c is one
# process linked with the shared helpers in tsq.c and the portable core.
# _QNX_SOURCE makes the QNX calls visible next to the strict POSIX level.
QNX_CFLAGS := $(OWN_CFLAGS) -D_QNX_SOURCE -Isrc/qnx
build/qnx$(SUFFIX)/qnx/tsq.o: src/qnx/tsq.c src/qnx/tsq.h $(HEADERS)
	@mkdir -p $(dir $@)
	$(QNX_CC) $(QNX_CFLAGS) -c $< -o $@

build/qnx$(SUFFIX)/bin/ts-%: src/qnx/ts-%.c src/qnx/tsq.h build/qnx$(SUFFIX)/qnx/tsq.o build/qnx$(SUFFIX)/libtwinslot.a
	@mkdir -p $(dir $@)
	$(QNX_CC) $(QNX_CFLAGS) $< build/qnx$(SUFFIX)/qnx/tsq.o build/qnx$(SUFFIX)/libtwinslot.a $(SSL_LIBS) -o $@

qnx-syntax:
	@for f in $(QNX_SRC); do \
	  $(HOST_CC) $(QNX_CFLAGS) -D__QNX__ -fsyntax-only -Itests/qnx_shim $$f || exit 1; \
	done; echo "qnx-syntax: $(words $(QNX_SRC)) files ok (host shim, not the QNX API)"

qnx:
	@test "$$(uname -s)" = QNX || { echo "make qnx runs natively on a QNX 8.0 target; use 'make host' here" >&2; exit 2; }
	$(MAKE) build/qnx$(SUFFIX)/libtwinslot.a $(patsubst tests/c/%.c,build/qnx$(SUFFIX)/tests/%,$(TEST_SRC)) \
	$(patsubst tools/%.c,build/qnx$(SUFFIX)/bin/%,$(TOOL_SRC)) \
	$(patsubst src/host/%.c,build/qnx$(SUFFIX)/bin/%,$(RUN_SRC)) $(QNX_BIN)

check: host
	python3 -m unittest discover -s tests -t .
	python3 -m unittest tests.test_gallery tests.test_borang

clean:
	rm -rf build
