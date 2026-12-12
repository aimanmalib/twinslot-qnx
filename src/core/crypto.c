/* SPDX-License-Identifier: Apache-2.0 */
/* Thin wrapper over the platform OpenSSL 3 EVP API; see include/twinslot/crypto.h. */
#include "twinslot/crypto.h"

#include <string.h>

#include <openssl/crypto.h>
#include <openssl/evp.h>

#if defined(TS_CRYPTO_MONOCYPHER)
#include "monocypher-ed25519.h"
#endif

int ts_sha256(uint8_t out[TS_SHA256_LEN], const uint8_t *msg, size_t len)
{
    static const uint8_t empty = 0;
    unsigned int out_len = 0;
    if (EVP_Digest(len ? msg : &empty, len, out, &out_len, EVP_sha256(), NULL) != 1 ||
        out_len != TS_SHA256_LEN) {
        ts_wipe(out, TS_SHA256_LEN);
        return TS_CRYPTO_ERR;
    }
    return TS_CRYPTO_OK;
}

struct ts_sha256_stream {
    EVP_MD_CTX *ctx;
};

ts_sha256_stream *ts_sha256_open(void)
{
    ts_sha256_stream *s = OPENSSL_zalloc(sizeof *s);
    if (s == NULL) {
        return NULL;
    }
    s->ctx = EVP_MD_CTX_new();
    if (s->ctx == NULL || EVP_DigestInit_ex(s->ctx, EVP_sha256(), NULL) != 1) {
        EVP_MD_CTX_free(s->ctx);
        OPENSSL_free(s);
        return NULL;
    }
    return s;
}

int ts_sha256_feed(ts_sha256_stream *s, const uint8_t *data, size_t len)
{
    if (len == 0) {
        return TS_CRYPTO_OK;
    }
    return EVP_DigestUpdate(s->ctx, data, len) == 1 ? TS_CRYPTO_OK : TS_CRYPTO_ERR;
}

int ts_sha256_close(ts_sha256_stream *s, uint8_t out[TS_SHA256_LEN])
{
    int rc = TS_CRYPTO_OK;
    if (out != NULL) {
        unsigned int out_len = 0;
        if (EVP_DigestFinal_ex(s->ctx, out, &out_len) != 1 || out_len != TS_SHA256_LEN) {
            ts_wipe(out, TS_SHA256_LEN);
            rc = TS_CRYPTO_ERR;
        }
    }
    EVP_MD_CTX_free(s->ctx);
    OPENSSL_free(s);
    return rc;
}

#if !defined(TS_CRYPTO_MONOCYPHER)

const char *ts_crypto_backend(void)
{
    return "openssl";
}

int ts_ed25519_public(uint8_t public_key[TS_ED25519_PUBLIC_LEN],
                      const uint8_t seed[TS_ED25519_SEED_LEN])
{
    size_t pub_len = TS_ED25519_PUBLIC_LEN;
    EVP_PKEY *pkey = EVP_PKEY_new_raw_private_key(EVP_PKEY_ED25519, NULL, seed, TS_ED25519_SEED_LEN);
    int ok = pkey != NULL &&
             EVP_PKEY_get_raw_public_key(pkey, public_key, &pub_len) == 1 &&
             pub_len == TS_ED25519_PUBLIC_LEN;
    EVP_PKEY_free(pkey);
    return ok ? TS_CRYPTO_OK : TS_CRYPTO_ERR;
}

int ts_ed25519_sign(uint8_t sig[TS_ED25519_SIG_LEN],
                    const uint8_t seed[TS_ED25519_SEED_LEN],
                    const uint8_t *msg, size_t len)
{
    static const uint8_t empty = 0;
    size_t sig_len = TS_ED25519_SIG_LEN;
    EVP_PKEY *pkey = EVP_PKEY_new_raw_private_key(EVP_PKEY_ED25519, NULL, seed, TS_ED25519_SEED_LEN);
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    /* Ed25519 is one-shot in OpenSSL: no digest is named, sign the whole message. */
    int ok = pkey != NULL && ctx != NULL &&
             EVP_DigestSignInit(ctx, NULL, NULL, NULL, pkey) == 1 &&
             EVP_DigestSign(ctx, sig, &sig_len, len ? msg : &empty, len) == 1 &&
             sig_len == TS_ED25519_SIG_LEN;
    EVP_MD_CTX_free(ctx);
    EVP_PKEY_free(pkey);
    if (!ok) {
        ts_wipe(sig, TS_ED25519_SIG_LEN);
    }
    return ok ? TS_CRYPTO_OK : TS_CRYPTO_ERR;
}

int ts_ed25519_verify(const uint8_t sig[TS_ED25519_SIG_LEN],
                      const uint8_t public_key[TS_ED25519_PUBLIC_LEN],
                      const uint8_t *msg, size_t len)
{
    static const uint8_t empty = 0;
    EVP_PKEY *pkey = EVP_PKEY_new_raw_public_key(EVP_PKEY_ED25519, NULL, public_key,
                                                 TS_ED25519_PUBLIC_LEN);
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    int ok = pkey != NULL && ctx != NULL &&
             EVP_DigestVerifyInit(ctx, NULL, NULL, NULL, pkey) == 1 &&
             EVP_DigestVerify(ctx, sig, TS_ED25519_SIG_LEN, len ? msg : &empty, len) == 1;
    EVP_MD_CTX_free(ctx);
    EVP_PKEY_free(pkey);
    return ok ? 1 : 0;
}

#else /* TS_CRYPTO_MONOCYPHER: second path, see docs/decisions/0002 */

const char *ts_crypto_backend(void)
{
    return "monocypher";
}

int ts_ed25519_public(uint8_t public_key[TS_ED25519_PUBLIC_LEN],
                      const uint8_t seed[TS_ED25519_SEED_LEN])
{
    uint8_t copy[TS_ED25519_SEED_LEN], secret[64];
    memcpy(copy, seed, sizeof copy); /* Monocypher wipes the seed it is given */
    crypto_ed25519_key_pair(secret, public_key, copy);
    ts_wipe(secret, sizeof secret);
    return TS_CRYPTO_OK;
}

int ts_ed25519_sign(uint8_t sig[TS_ED25519_SIG_LEN],
                    const uint8_t seed[TS_ED25519_SEED_LEN],
                    const uint8_t *msg, size_t len)
{
    uint8_t copy[TS_ED25519_SEED_LEN], secret[64], public_key[TS_ED25519_PUBLIC_LEN];
    memcpy(copy, seed, sizeof copy);
    crypto_ed25519_key_pair(secret, public_key, copy);
    crypto_ed25519_sign(sig, secret, msg, len);
    ts_wipe(secret, sizeof secret);
    return TS_CRYPTO_OK;
}

int ts_ed25519_verify(const uint8_t sig[TS_ED25519_SIG_LEN],
                      const uint8_t public_key[TS_ED25519_PUBLIC_LEN],
                      const uint8_t *msg, size_t len)
{
    return crypto_ed25519_check(sig, public_key, msg, len) == 0;
}

#endif

int ts_bytes_equal(const uint8_t *a, const uint8_t *b, size_t len)
{
    return CRYPTO_memcmp(a, b, len) == 0;
}

void ts_wipe(void *buf, size_t len)
{
    OPENSSL_cleanse(buf, len);
}
