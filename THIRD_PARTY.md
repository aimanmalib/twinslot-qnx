# Third-party code

twinslot-qnx is my own code under Apache-2.0, except for the items below. I wrote no
cryptographic primitive. Exact versions and SHA-256 pins are in `third_party/VERSIONS`.

| Component | How it is used | Licence | Where |
|---|---|---|---|
| [jsmn](https://github.com/zserge/jsmn) 1.1.0 | JSON tokenizer for update metadata. Vendored unchanged. | MIT | `third_party/vendor/jsmn/` (licence next to the file) |
| [OpenSSL](https://www.openssl.org/) 3 `libcrypto` | Ed25519 signature checks (RFC 8032) and SHA-256 (FIPS 180-4) through the EVP interface. System library, linked dynamically, not vendored. | Apache-2.0 | Provided by the host OS and by the QNX 8.0 target |
| [Monocypher](https://monocypher.org/) 4.0.2 | Second path only (`make host CRYPTO=monocypher`), for a target whose OpenSSL lacks Ed25519. Downloaded at build time by `scripts/fetch-monocypher.sh`, each file checked against its pin. Not committed. | BSD-2-Clause OR CC0-1.0 (used under BSD-2-Clause) | `build/third_party/monocypher/` (ignored by git) |
| [Geist and Geist Mono](https://github.com/vercel/geist-font) | Typefaces of the replay dashboard in `ui/`, latin subset, self-hosted (the page loads nothing from the network). Copied unchanged. | SIL OFL 1.1 | `ui/fonts/` (licence in `ui/fonts/OFL.txt`) |

## Rules I keep

- Vendored files are never edited. The test suite recomputes their SHA-256 and compares it with
  `third_party/VERSIONS`.
- Only `src/core/crypto.c` includes an OpenSSL header. A test fails if any other file does.
- No Monocypher source is kept in the repository. A test fails if one appears.
- Test keys in this repository are labelled "TEST KEY, do not use in a vehicle".

## Not used

No code is copied from other OTA update clients. Uptane is cited only as the published threat
model this prototype studies; twinslot-qnx is Uptane-style, not a conformant implementation.
