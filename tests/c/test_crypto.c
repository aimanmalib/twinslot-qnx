/* SPDX-License-Identifier: Apache-2.0 */
/*
 * Host/target test driver for the crypto facade. Driven by tests/test_crypto.py.
 *   test_crypto ed25519 <seed-hex> <public-hex> <msg-hex|-> <sig-hex>
 *       derive, sign and verify against a known-answer vector
 *   test_crypto verify <public-hex> <msg-hex|-> <sig-hex>
 *       verify only: prints "valid" or "invalid" and exits 0
 *   test_crypto sha256 <msg-hex|-> <digest-hex>
 *   test_crypto backend
 * Prints "ok" and exits 0, or prints the failed check and exits 1.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "twinslot/crypto.h"

#define MAX_MSG 4096

static int unhex(const char *s, uint8_t *out, size_t cap, size_t *len)
{
    size_t n = strlen(s);
    if (strcmp(s, "-") == 0) {
        *len = 0;
        return 0;
    }
    if (n % 2 != 0 || n / 2 > cap) {
        return -1;
    }
    for (size_t i = 0; i < n / 2; i++) {
        unsigned v;
        if (sscanf(s + 2 * i, "%2x", &v) != 1) {
            return -1;
        }
        out[i] = (uint8_t)v;
    }
    *len = n / 2;
    return 0;
}

static int fail(const char *what)
{
    printf("FAIL: %s\n", what);
    return 1;
}

static int run_ed25519(char **argv)
{
    uint8_t seed[64], pub[64], sig[128], msg[MAX_MSG + 1];
    size_t seed_len, pub_len, sig_len, msg_len;
    if (unhex(argv[0], seed, sizeof seed, &seed_len) || seed_len != TS_ED25519_SEED_LEN ||
        unhex(argv[1], pub, sizeof pub, &pub_len) || pub_len != TS_ED25519_PUBLIC_LEN ||
        unhex(argv[2], msg, MAX_MSG, &msg_len) ||
        unhex(argv[3], sig, sizeof sig, &sig_len) || sig_len != TS_ED25519_SIG_LEN) {
        return fail("bad hex argument");
    }
    uint8_t got_pub[TS_ED25519_PUBLIC_LEN], got_sig[TS_ED25519_SIG_LEN];
    if (ts_ed25519_public(got_pub, seed) != TS_CRYPTO_OK) {
        return fail("public key derivation reported an error");
    }
    if (!ts_bytes_equal(got_pub, pub, sizeof got_pub)) {
        return fail("derived public key differs");
    }
    if (ts_ed25519_sign(got_sig, seed, msg, msg_len) != TS_CRYPTO_OK) {
        return fail("signing reported an error");
    }
    ts_wipe(seed, sizeof seed);
    if (!ts_bytes_equal(got_sig, sig, sizeof got_sig)) {
        return fail("signature differs");
    }
    if (!ts_ed25519_verify(sig, pub, msg, msg_len)) {
        return fail("valid signature rejected");
    }
    sig[0] ^= 0x01;
    if (ts_ed25519_verify(sig, pub, msg, msg_len)) {
        return fail("tampered signature accepted");
    }
    sig[0] ^= 0x01;
    msg[msg_len] = 0x00; /* one extra byte: a different message */
    if (ts_ed25519_verify(sig, pub, msg, msg_len + 1)) {
        return fail("signature accepted for a different message");
    }
    puts("ok");
    return 0;
}

static int run_verify(char **argv)
{
    uint8_t pub[64], sig[128], msg[MAX_MSG];
    size_t pub_len, sig_len, msg_len;
    if (unhex(argv[0], pub, sizeof pub, &pub_len) || pub_len != TS_ED25519_PUBLIC_LEN ||
        unhex(argv[1], msg, sizeof msg, &msg_len) ||
        unhex(argv[2], sig, sizeof sig, &sig_len) || sig_len != TS_ED25519_SIG_LEN) {
        return fail("bad hex argument");
    }
    puts(ts_ed25519_verify(sig, pub, msg, msg_len) ? "valid" : "invalid");
    return 0;
}

static int run_sha256(char **argv)
{
    uint8_t msg[MAX_MSG], want[TS_SHA256_LEN + 1], got[TS_SHA256_LEN];
    size_t msg_len, want_len;
    if (unhex(argv[0], msg, sizeof msg, &msg_len) ||
        unhex(argv[1], want, sizeof want, &want_len) || want_len != TS_SHA256_LEN) {
        return fail("bad hex argument");
    }
    if (ts_sha256(got, msg, msg_len) != TS_CRYPTO_OK) {
        return fail("sha256 reported an error");
    }
    if (!ts_bytes_equal(got, want, sizeof got)) {
        return fail("digest differs");
    }
    puts("ok");
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 6 && strcmp(argv[1], "ed25519") == 0) {
        return run_ed25519(argv + 2);
    }
    if (argc == 5 && strcmp(argv[1], "verify") == 0) {
        return run_verify(argv + 2);
    }
    if (argc == 4 && strcmp(argv[1], "sha256") == 0) {
        return run_sha256(argv + 2);
    }
    if (argc == 2 && strcmp(argv[1], "backend") == 0) {
        puts(ts_crypto_backend());
        return 0;
    }
    fprintf(stderr, "usage: %s ed25519 SEED PUB MSG SIG | verify PUB MSG SIG | sha256 MSG DIGEST | backend\n",
            argv[0]);
    return 2;
}
