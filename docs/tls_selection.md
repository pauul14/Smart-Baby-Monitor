# Network stack and TLS library selection (2026-11-18)

## Decision
| component | selected | replaces plan | why |
|---|---|---|---|
| TLS | **Mbed TLS 3.6.8** (LTS, released 2026-11-16 with security fixes) | Mbed TLS 2.16.2 from STM32CubeF4 1.28.1 (2019, branch end-of-life) | supported, patched release; 3.6 keeps the legacy crypto API (entropy/CTR-DRBG/ECP) → smallest port effort |
| TCP/IP | **lwIP 2.2.1** (latest stable tag) | lwIP 2.1.2 from STM32CubeF4 | newest stable with upstream fixes; raw API only; same major API |
| TLS ↔ TCP glue | own `src/net/tls_client.c` (Mbed TLS `ssl_set_bio`) on lwIP raw TCP | lwIP `altcp_tls_mbedtls` | lwIP 2.2.1's adapter still includes `mbedtls/certs.h` and `mbedtls/ssl_internal.h` (removed in Mbed TLS 3.0), so it only works with the unsupported 2.x line |

Sources, verified downloads (official release channels; extracted with path-safe extraction):
- `mbedtls-3.6.8.tar.bz2` from GitHub release `mbedtls-3.6.8`; SHA-256
  `bc54b818e87f49c0b3281dd85d24adaede0e63b4e822e3fbd49c005a38b9595b` = official `*-sha256sum.txt`.
- lwIP tag `STABLE-2_2_1_RELEASE` archive; SHA-256 `ce0b7461c0ad9602c376f0bf07c5eb7253b48c7bf66f011c6bf3e2a96731c539`
  (no upstream checksum published; recorded here).
Vendored unmodified: `lib/mbedtls/` (library/, include/, LICENSE, ChangeLog), `lib/lwip/`
(core, IPv4, Ethernet, headers, COPYING).

## Support window (from upstream BRANCHES.md and the 3.6.8 release notes)
Mbed TLS 3.6 LTS is maintained until **28 March 2027**; 4.1 LTS until March 2029.
Upstream recommends 4.1 for TLS users. 3.6.8 was chosen because the course
deliverable falls inside the 3.6 window and 4.x moves all cryptography to PSA /
TF-PSA-Crypto (larger port, new entropy driver, larger code). **If this firmware
were kept in service after March 2027 it must migrate to 4.1.x LTS.**

## Configuration (`src/net/bm_mbedtls_config.h`)
TLS 1.2 client only; `TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256`, secp256r1;
`MBEDTLS_SSL_VERIFY_REQUIRED` with one pinned private CA and host check against the
server's IP SAN; extended master secret; no TLS 1.3, no PSA, no session tickets;
record buffers IN 4096 / OUT 2048. Entropy: STM32 TRNG via `mbedtls_hardware_poll`
(fails closed on RNG seed/clock errors). **Limitation:** no `MBEDTLS_HAVE_TIME` —
certificate validity dates are not checked (no trusted clock at boot); chain, signature
and IP SAN are checked.

## Verification so far (offline)
`tests/net/test_tls_host.py` builds the firmware TLS/HTTP code with Mbed TLS 3.6.8 for
the host and runs it against the real backend over loopback HTTPS
(`evidence/offline/tls_host_client.json`):
| case | result |
|---|---|
| valid CA + device token | handshake 0, HTTP 200, second request on the same session 200 |
| wrong token | HTTP 401 over TLS |
| untrusted CA | handshake rejected, X.509 flag `NOT_TRUSTED` (8) |
| wrong expected IP | handshake rejected, flag `CN_MISMATCH` (4) |
| Mbed TLS heap | peak 11,425 B, 0 B leaked after free (32-bit host) |

Firmware link check `env:netcheck` (synthetic, non-working credentials): 161,956 B flash
(sectors 0–5), 70,904 B static SRAM (lwIP pools 10 KB heap + 8×1536 B pbufs, TLS
context, RW007 buffers) + 48 KB FreeRTOS heap in CCM shared by task stacks and Mbed TLS.

## Not yet verified (needs hardware)
RW007 framing and join on this module; handshake time on the Cortex-M4 (ECDHE + ECDSA
P-256 verify, expected seconds rather than milliseconds); free-heap minimum with all
tasks running; Wi-Fi loss/recovery behaviour.
