/* SPDX-License-Identifier: Apache-2.0 */
/*
 * twinslot crypto facade. The only place that touches the vendored
 * Monocypher API; the rest of twinslot calls these functions.
 * No primitive is implemented here: Ed25519 and SHA-512 come from
 * Monocypher (third_party/vendor/monocypher).
 */
#ifndef TWINSLOT_CRYPTO_H
#define TWINSLOT_CRYPTO_H

#include <stddef.h>
#include <stdint.h>

#define TS_SHA512_LEN 64
#define TS_ED25519_SEED_LEN 32
#define TS_ED25519_SECRET_LEN 64
#define TS_ED25519_PUBLIC_LEN 32
#define TS_ED25519_SIG_LEN 64

/* SHA-512 of msg[0..len). */
void ts_sha512(uint8_t out[TS_SHA512_LEN], const uint8_t *msg, size_t len);

/* Derive an Ed25519 key pair (RFC 8032) from a 32-byte seed.
 * The seed is read, not modified. */
void ts_ed25519_keypair(uint8_t secret[TS_ED25519_SECRET_LEN],
                        uint8_t public_key[TS_ED25519_PUBLIC_LEN],
                        const uint8_t seed[TS_ED25519_SEED_LEN]);

/* Sign msg with an expanded secret key from ts_ed25519_keypair. */
void ts_ed25519_sign(uint8_t sig[TS_ED25519_SIG_LEN],
                     const uint8_t secret[TS_ED25519_SECRET_LEN],
                     const uint8_t *msg, size_t len);

/* Returns 1 when sig is a valid signature of msg under public_key, else 0. */
int ts_ed25519_verify(const uint8_t sig[TS_ED25519_SIG_LEN],
                      const uint8_t public_key[TS_ED25519_PUBLIC_LEN],
                      const uint8_t *msg, size_t len);

/* Constant-time comparison of two byte strings of equal length.
 * Returns 1 when equal, else 0. */
int ts_bytes_equal(const uint8_t *a, const uint8_t *b, size_t len);

/* Overwrite a secret buffer so the compiler cannot elide it. */
void ts_wipe(void *buf, size_t len);

#endif
