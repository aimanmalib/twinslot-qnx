# Changelog

All notable changes to this project are listed here. Versions follow [Semantic Versioning](https://semver.org/).

## Unreleased

### Added

- README for judges: what the project proves, honest limits, architecture picture and a real host test run.
- Community files: contributing guide, code of conduct, security policy, issue and pull request templates.
- Crypto facade over the platform OpenSSL 3 library: Ed25519 and SHA-256 through EVP, tested with RFC 8032 and FIPS 180-4 vectors.
- Build skeleton with strict C11, a local quality gate and host CI.

### Removed

- Vendored Monocypher. It is now an optional build-time fetch with pinned checksums.
