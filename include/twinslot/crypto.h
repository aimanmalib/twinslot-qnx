/* SPDX-License-Identifier: Apache-2.0 */
/*
 * twinslot crypto facade. The only file that talks to a crypto library is
 * src/core/crypto.c; the rest of twinslot calls these functions.
 * No primitive is implemented in twinslot. Ed25519 (RFC 8032) and SHA-256
 * (FIPS 180-4) come from the platform OpenSSL 3 libcrypto through its EVP
 * interface. Build option CRYPTO=monocypher takes Ed25519 from Monocypher
 * 4.0.2 instead (fetched at build time, pinned by checksum); SHA-256 still
 * comes from OpenSSL.
 *
 * Every function fails closed: a library error is reported as an error or
 * as "signature not valid", never as success, and never aborts.
 */
#ifndef TWINSLOT_CRYPTO_H
#define TWINSLOT_CRYPTO_H

#include <stddef.h>
#include <stdint.h>

#define TS_SHA256_LEN 32
#define TS_ED25519_SEED_LEN 32
#define TS_ED25519_PUBLIC_LEN 32
#define TS_ED25519_SIG_LEN 64

enum ts_crypto_status {
    TS_CRYPTO_OK = 0,
    TS_CRYPTO_ERR = -1 /* the crypto library refused or failed */
};

/* SHA-256 of msg[0..len). Returns TS_CRYPTO_OK or TS_CRYPTO_ERR. */
int ts_sha256(uint8_t out[TS_SHA256_LEN], const uint8_t *msg, size_t len);

/* Streaming SHA-256 for files too large to hold in memory (update images).
 * open -> feed* -> close. close writes the digest when out is not NULL and
 * always frees the stream; feed/close return TS_CRYPTO_ERR on library error. */
typedef struct ts_sha256_stream ts_sha256_stream;
ts_sha256_stream *ts_sha256_open(void);
int ts_sha256_feed(ts_sha256_stream *s, const uint8_t *data, size_t len);
int ts_sha256_close(ts_sha256_stream *s, uint8_t out[TS_SHA256_LEN]);

/* Public key for a 32-byte Ed25519 seed (the RFC 8032 private key). */
int ts_ed25519_public(uint8_t public_key[TS_ED25519_PUBLIC_LEN],
                      const uint8_t seed[TS_ED25519_SEED_LEN]);

/* Sign msg with the key derived from seed. Used by tools/ts-repo only;
 * the update client verifies and never signs. */
int ts_ed25519_sign(uint8_t sig[TS_ED25519_SIG_LEN],
                    const uint8_t seed[TS_ED25519_SEED_LEN],
                    const uint8_t *msg, size_t len);

/* Returns 1 when sig is a valid signature of msg under public_key.
 * Returns 0 for an invalid signature and for any library error. */
int ts_ed25519_verify(const uint8_t sig[TS_ED25519_SIG_LEN],
                      const uint8_t public_key[TS_ED25519_PUBLIC_LEN],
                      const uint8_t *msg, size_t len);

/* Name of the Ed25519 backend in this build: "openssl" or "monocypher". */
const char *ts_crypto_backend(void);

/* Constant-time comparison of two byte strings of equal length.
 * Returns 1 when equal, else 0. */
int ts_bytes_equal(const uint8_t *a, const uint8_t *b, size_t len);

/* Overwrite a secret buffer so the compiler cannot elide it. */
void ts_wipe(void *buf, size_t len);

#endif
