# 0002 Crypto from the platform OpenSSL 3

Status: accepted. Replaces point 5 of 0001 ("Crypto is vendored").

## Context

The first skeleton vendored Monocypher 4.0.2 (Ed25519 and SHA-512) into
`third_party/vendor/monocypher/`. That put almost 3,000 lines of third-party C into the
repository, and my repository quality gate flags a large file that appears in one commit. It also
meant reviewers had to trust a copy instead of the library their OS already ships.

OpenSSL 3 is present on both sides I build for: the Linux host (development headers in the
`libssl-dev` package) and the QNX 8.0 target, which ships `openssl/evp.h` and `libcrypto.so.3`.
OpenSSL has offered Ed25519 through EVP since 1.1.1.

## Decision

1. Ed25519 and SHA-256 come from OpenSSL 3 `libcrypto` through EVP:
   `EVP_PKEY_new_raw_public_key(EVP_PKEY_ED25519, ...)` with one-shot `EVP_DigestVerify`, and
   `EVP_Digest(..., EVP_sha256(), ...)`. Signing and key derivation (`EVP_PKEY_new_raw_private_key`,
   `EVP_DigestSign`) exist for the repository tool only; the client only verifies.
2. `src/core/crypto.c` stays the single facade. No other file includes an OpenSSL header; a test
   enforces it. Library errors become an error code or "signature not valid". Nothing aborts.
3. The metadata hash is SHA-256 (it was SHA-512 in the skeleton). Uptane-style metadata commonly
   names sha256, and every OpenSSL build has it.
4. Monocypher is removed from the repository in a normal commit; history is not rewritten.
5. Second path, only if a target's OpenSSL turns out to lack Ed25519 (to be measured on the
   target, not assumed): `make host CRYPTO=monocypher` runs `scripts/fetch-monocypher.sh`, which
   downloads each Monocypher 4.0.2 file from the pinned upstream commit into
   `build/third_party/monocypher/` (ignored by git), checks it against the SHA-256 pinned in
   `third_party/VERSIONS` and stops on any mismatch. In that build Ed25519 comes from Monocypher
   and SHA-256 still from OpenSSL. Per-file pins are used instead of a release tarball because
   the same file hashes were already reviewed in the skeleton commit.
6. jsmn 1.1.0 stays vendored. It is one small header with no alternative in the platform.

## Tests

RFC 8032 section 7.1 TEST 1 to TEST 3 (derive, sign, verify), verify-only checks (one changed
signature byte, changed message, other key, all-zero key: all refused), SHA-256 against the
FIPS 180-4 examples ("abc", empty, 448-bit) and against Python `hashlib` on seeded random input.
`TWINSLOT_CRYPTO=monocypher` runs the same suite on the second path.

## Consequences

- Building needs OpenSSL 3 development files. CI installs `libssl-dev` (an Ubuntu package; no
  QNX software is used in CI).
- Correctness of the primitives rests on the platform OpenSSL, which is maintained and patched
  by the OS vendor instead of by me.
- Rollback: revert this commit. That brings the vendored files back, and with them the quality
  gate finding, so do it only together with another answer to that finding.
