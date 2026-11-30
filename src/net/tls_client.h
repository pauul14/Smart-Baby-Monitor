/*
 * tls_client.h - transport-neutral HTTPS/1.1 client on Mbed TLS 3.6 (one connection).
 *
 * The caller supplies byte-stream callbacks (lwIP raw TCP on the board, Windows
 * sockets in host tests) and a poll hook that services the transport while the
 * client waits (rw007_poll + lwIP timers on the board). No dynamic allocation in
 * this module; Mbed TLS allocates through the platform calloc/free.
 */
#ifndef BM_TLS_CLIENT_H
#define BM_TLS_CLIENT_H

#include <stddef.h>
#include <stdint.h>
#include "mbedtls/ctr_drbg.h"
#include "mbedtls/entropy.h"
#include "mbedtls/ssl.h"
#include "mbedtls/x509_crt.h"

typedef struct {
    void *ctx;
    /* return bytes moved, 0 = would block, < 0 = transport closed/failed */
    int (*send)(void *ctx, const unsigned char *buf, size_t len);
    int (*recv)(void *ctx, unsigned char *buf, size_t len);
    void (*poll)(void *ctx, uint32_t max_wait_ms);   /* service the transport */
    uint32_t (*now_ms)(void);
} bm_transport_t;

typedef struct {
    mbedtls_ssl_context ssl;
    mbedtls_ssl_config conf;
    mbedtls_x509_crt ca;
    mbedtls_entropy_context entropy;
    mbedtls_ctr_drbg_context drbg;
    bm_transport_t tr;
    int connected;          /* handshake done */
    int last_err;           /* last Mbed TLS / transport error */
    uint32_t verify_flags;  /* X.509 verification result flags */
} bm_tls_t;

/* One-time setup: parse the CA (PEM, NUL-terminated), seed the DRBG, configure TLS 1.2
 * client with mandatory verification against `host` (IP literal or name). */
int bm_tls_init(bm_tls_t *t, const char *ca_pem, const char *host, const bm_transport_t *tr);
/* Run the handshake until done, error or timeout. Returns 0 on success. */
int bm_tls_handshake(bm_tls_t *t, uint32_t timeout_ms);
/* POST `body` to `path`; on success returns the HTTP status and copies the response
 * body (NUL-terminated) to resp. Negative on transport/TLS/parse errors. */
int bm_https_post(bm_tls_t *t, const char *host, const char *path, const char *bearer, const char *body,
                  size_t body_len, char *resp, size_t resp_cap, uint32_t timeout_ms);
/* Send close_notify (best effort) and reset the session for a new connection. */
void bm_tls_close(bm_tls_t *t);
void bm_tls_free(bm_tls_t *t);

#endif
