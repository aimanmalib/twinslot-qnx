# Security policy

twinslot-qnx is an **educational prototype, not production automotive software**. Do not use it in a vehicle, and do not use the test keys in this repository for anything real.

## Reporting a problem

Still, I want to know when the verifier accepts something it should refuse. Please email hello@sasateguh.com with:

- the commit you tested,
- the metadata or package that got through (test keys only),
- what you expected and what happened.

Please do not open a public issue for a bypass. I will reply within a week.

## Scope

In scope: the metadata verifier, the installer journal and the QNX process layer in `src/`. Out of scope: the vendored jsmn parser (report upstream) and the platform OpenSSL library.
