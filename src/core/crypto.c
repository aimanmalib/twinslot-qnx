/* SPDX-License-Identifier: Apache-2.0 */
/* Thin wrapper over vendored Monocypher; see include/twinslot/crypto.h. */
#include "twinslot/crypto.h"

#include <string.h>

#include "monocypher.h"
#include "monocypher-ed25519.h"

void ts_sha512(uint8_t out[TS_SHA512_LEN], const uint8_t *msg, size_t len)
{
    crypto_sha512(out, msg, len);
}

void ts_ed25519_keypair(uint8_t secret[TS_ED25519_SECRET_LEN],
                        uint8_t public_key[TS_ED25519_PUBLIC_LEN],
                        const uint8_t seed[TS_ED25519_SEED_LEN])
{
    /* Monocypher wipes the seed it is given; hand it a copy. */
    uint8_t copy[TS_ED25519_SEED_LEN];
    memcpy(copy, seed, sizeof copy);
    crypto_ed25519_key_pair(secret, public_key, copy);
}

void ts_ed25519_sign(uint8_t sig[TS_ED25519_SIG_LEN],
                     const uint8_t secret[TS_ED25519_SECRET_LEN],
                     const uint8_t *msg, size_t len)
{
    crypto_ed25519_sign(sig, secret, msg, len);
}

int ts_ed25519_verify(const uint8_t sig[TS_ED25519_SIG_LEN],
                      const uint8_t public_key[TS_ED25519_PUBLIC_LEN],
                      const uint8_t *msg, size_t len)
{
    return crypto_ed25519_check(sig, public_key, msg, len) == 0;
}

int ts_bytes_equal(const uint8_t *a, const uint8_t *b, size_t len)
{
    uint8_t diff = 0;
    for (size_t i = 0; i < len; i++) {
        diff |= (uint8_t)(a[i] ^ b[i]);
    }
    return diff == 0;
}

void ts_wipe(void *buf, size_t len)
{
    crypto_wipe(buf, len);
}
