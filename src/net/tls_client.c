/*
 * tls_client.c - see tls_client.h.
 */
#include "tls_client.h"
#include "mini_printf.h"
#include <string.h>

/* Same numeric values as MBEDTLS_ERR_NET_SEND_FAILED / RECV_FAILED (net_sockets.c is not built). */
#define BM_ERR_SEND (-0x004E)
#define BM_ERR_RECV (-0x004C)

static long strtol_simple(const char *s)
{
    long v = 0;
    int digits = 0;
    while (*s >= '0' && *s <= '9' && digits < 9) { v = v * 10 + (*s++ - '0'); digits++; }
    return digits ? v : -1;
}

static int bio_send(void *p, const unsigned char *buf, size_t len)
{
    bm_tls_t *t = (bm_tls_t *)p;
    int n = t->tr.send(t->tr.ctx, buf, len);
    if (n == 0) return MBEDTLS_ERR_SSL_WANT_WRITE;
    return n < 0 ? BM_ERR_SEND : n;
}

static int bio_recv(void *p, unsigned char *buf, size_t len)
{
    bm_tls_t *t = (bm_tls_t *)p;
    int n = t->tr.recv(t->tr.ctx, buf, len);
    if (n == 0) return MBEDTLS_ERR_SSL_WANT_READ;
    return n < 0 ? BM_ERR_RECV : n;
}

int bm_tls_init(bm_tls_t *t, const char *ca_pem, const char *host, const bm_transport_t *tr)
{
    static const int suites[] = {MBEDTLS_TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256, 0};
    static const uint16_t groups[] = {MBEDTLS_SSL_IANA_TLS_GROUP_SECP256R1, MBEDTLS_SSL_IANA_TLS_GROUP_NONE};
    memset(t, 0, sizeof *t);
    t->tr = *tr;
    mbedtls_ssl_init(&t->ssl);
    mbedtls_ssl_config_init(&t->conf);
    mbedtls_x509_crt_init(&t->ca);
    mbedtls_entropy_init(&t->entropy);
    mbedtls_ctr_drbg_init(&t->drbg);
    static const unsigned char pers[] = "bm-tls-client";
    int r = mbedtls_ctr_drbg_seed(&t->drbg, mbedtls_entropy_func, &t->entropy, pers, sizeof pers - 1);
    if (r == 0) r = mbedtls_x509_crt_parse(&t->ca, (const unsigned char *)ca_pem, strlen(ca_pem) + 1);
    if (r == 0) r = mbedtls_ssl_config_defaults(&t->conf, MBEDTLS_SSL_IS_CLIENT, MBEDTLS_SSL_TRANSPORT_STREAM,
                                                MBEDTLS_SSL_PRESET_DEFAULT);
    if (r == 0) {
        mbedtls_ssl_conf_authmode(&t->conf, MBEDTLS_SSL_VERIFY_REQUIRED);
        mbedtls_ssl_conf_ca_chain(&t->conf, &t->ca, NULL);
        mbedtls_ssl_conf_rng(&t->conf, mbedtls_ctr_drbg_random, &t->drbg);
        mbedtls_ssl_conf_ciphersuites(&t->conf, suites);
        mbedtls_ssl_conf_groups(&t->conf, groups);
        mbedtls_ssl_conf_min_tls_version(&t->conf, MBEDTLS_SSL_VERSION_TLS1_2);
        mbedtls_ssl_conf_max_tls_version(&t->conf, MBEDTLS_SSL_VERSION_TLS1_2);
        r = mbedtls_ssl_setup(&t->ssl, &t->conf);
    }
    if (r == 0) r = mbedtls_ssl_set_hostname(&t->ssl, host);
    if (r == 0) mbedtls_ssl_set_bio(&t->ssl, t, bio_send, bio_recv, NULL);
    t->last_err = r;
    return r;
}

int bm_tls_handshake(bm_tls_t *t, uint32_t timeout_ms)
{
    uint32_t t0 = t->tr.now_ms();
    for (;;) {
        int r = mbedtls_ssl_handshake(&t->ssl);
        if (r == 0) {
            t->connected = 1;
            t->last_err = 0;
            return 0;
        }
        if (r != MBEDTLS_ERR_SSL_WANT_READ && r != MBEDTLS_ERR_SSL_WANT_WRITE) {
            t->verify_flags = mbedtls_ssl_get_verify_result(&t->ssl);
            t->last_err = r;
            return r;
        }
        if ((uint32_t)(t->tr.now_ms() - t0) > timeout_ms) {
            t->last_err = MBEDTLS_ERR_SSL_TIMEOUT;
            return t->last_err;
        }
        t->tr.poll(t->tr.ctx, 20);
    }
}

static int write_all(bm_tls_t *t, const unsigned char *p, size_t n, uint32_t deadline_from, uint32_t timeout_ms)
{
    while (n) {
        int r = mbedtls_ssl_write(&t->ssl, p, n);
        if (r > 0) { p += r; n -= (size_t)r; continue; }
        if (r != MBEDTLS_ERR_SSL_WANT_READ && r != MBEDTLS_ERR_SSL_WANT_WRITE) return r;
        if ((uint32_t)(t->tr.now_ms() - deadline_from) > timeout_ms) return MBEDTLS_ERR_SSL_TIMEOUT;
        t->tr.poll(t->tr.ctx, 20);
    }
    return 0;
}

/* Case-insensitive search for a header name at line starts; returns value pointer. */
static const char *header(const char *h, const char *name)
{
    size_t nl = strlen(name);
    for (const char *p = h; p && *p; p = strstr(p, "\r\n")) {
        if (*p == '\r') p += 2;
        size_t i = 0;
        while (i < nl && p[i] && ((p[i] | 0x20) == (name[i] | 0x20))) i++;
        if (i == nl && p[i] == ':') {
            p += nl + 1;
            while (*p == ' ') p++;
            return p;
        }
    }
    return NULL;
}

int bm_https_post(bm_tls_t *t, const char *host, const char *path, const char *bearer, const char *body,
                  size_t body_len, char *resp, size_t resp_cap, uint32_t timeout_ms)
{
    uint32_t t0 = t->tr.now_ms();
    if (!t->connected) {
        int r = bm_tls_handshake(t, timeout_ms);
        if (r) return r;
    }
    char hdr[320];
    int hl = sig_snprintf(hdr, sizeof hdr,
                          "POST %s HTTP/1.1\r\nHost: %s\r\nAuthorization: Bearer %s\r\nContent-Type: application/json\r\n"
                          "Content-Length: %u\r\nConnection: keep-alive\r\n\r\n",
                          path, host, bearer, (unsigned)body_len);
    if (hl <= 0 || hl >= (int)sizeof hdr) return -1001;
    int r = write_all(t, (const unsigned char *)hdr, (size_t)hl, t0, timeout_ms);
    if (r == 0) r = write_all(t, (const unsigned char *)body, body_len, t0, timeout_ms);
    if (r) { t->last_err = r; t->connected = 0; return r; }

    /* read headers + body into resp (bounded) */
    size_t got = 0;
    long content_len = -1;
    char *body_start = NULL;
    while (resp_cap > 1) {
        if (body_start && content_len >= 0 && (size_t)(resp + got - body_start) >= (size_t)content_len) break;
        if (got + 1 >= resp_cap) { t->connected = 0; return -1002; }   /* response larger than buffer */
        r = mbedtls_ssl_read(&t->ssl, (unsigned char *)resp + got, resp_cap - 1 - got);
        if (r > 0) {
            got += (size_t)r;
            resp[got] = 0;
            if (!body_start) {
                char *e = strstr(resp, "\r\n\r\n");
                if (e) {
                    body_start = e + 4;
                    const char *cl = header(resp, "Content-Length");
                    content_len = cl ? strtol_simple(cl) : -1;
                    if (content_len < 0) { t->connected = 0; return -1003; }   /* chunked/unknown: not supported */
                }
            }
            continue;
        }
        if (r == MBEDTLS_ERR_SSL_WANT_READ || r == MBEDTLS_ERR_SSL_WANT_WRITE) {
            if ((uint32_t)(t->tr.now_ms() - t0) > timeout_ms) { t->connected = 0; return MBEDTLS_ERR_SSL_TIMEOUT; }
            t->tr.poll(t->tr.ctx, 20);
            continue;
        }
        t->last_err = r;
        t->connected = 0;
        return r;          /* peer closed or TLS error */
    }
    int status = 0;
    if (strncmp(resp, "HTTP/1.1 ", 9) == 0) status = (int)strtol_simple(resp + 9);
    const char *conn = header(resp, "Connection");
    if (conn && (conn[0] | 0x20) == 'c') t->connected = 0;    /* server will close */
    size_t blen = (size_t)content_len;
    memmove(resp, body_start, blen);
    resp[blen] = 0;
    return status;
}

void bm_tls_close(bm_tls_t *t)
{
    if (t->connected) (void)mbedtls_ssl_close_notify(&t->ssl);
    (void)mbedtls_ssl_session_reset(&t->ssl);
    t->connected = 0;
}

void bm_tls_free(bm_tls_t *t)
{
    mbedtls_ssl_free(&t->ssl);
    mbedtls_ssl_config_free(&t->conf);
    mbedtls_x509_crt_free(&t->ca);
    mbedtls_ctr_drbg_free(&t->drbg);
    mbedtls_entropy_free(&t->entropy);
}
