// HOST TOOL (not a unit test file for run_offline_checks' generic loop): HTTPS client test driver.
/*
 * tls_https_client.c - drives src/net/tls_client.c (the firmware TLS/HTTP code) over
 * Windows sockets against the real backend. Prints one JSON result line.
 * Usage: tls_https_client <ip> <port> <ca.pem> <expected-host> <token> <body.json>
 */
#define _CRT_RAND_S
#include <winsock2.h>
#include <ws2tcpip.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>
#include "mbedtls/platform.h"
#include "tls_client.h"

static size_t g_cur, g_peak, g_allocs;
typedef union { size_t n; double align; } hdr_t;   /* keeps returned blocks 8-byte aligned */
static void *cnt_calloc(size_t n, size_t s)
{
    size_t b = n * s;
    hdr_t *h = (hdr_t *)calloc(1, sizeof(hdr_t) + b);
    if (!h) return NULL;
    h->n = b; g_cur += b; g_allocs++;
    if (g_cur > g_peak) g_peak = g_cur;
    return h + 1;
}
static void cnt_free(void *p)
{
    if (!p) return;
    hdr_t *h = (hdr_t *)p - 1;
    g_cur -= h->n;
    free(h);
}

int mbedtls_hardware_poll(void *data, unsigned char *out, size_t len, size_t *olen)
{
    (void)data;
    for (size_t i = 0; i < len; i += 4) {
        unsigned int v;
        if (rand_s(&v) != 0) return -1;
        for (int k = 0; k < 4 && i + k < len; k++) out[i + k] = (unsigned char)(v >> (8 * k));
    }
    *olen = len;
    return 0;
}

static SOCKET g_s;
static int t_send(void *c, const unsigned char *b, size_t n) { (void)c; int r = send(g_s, (const char *)b, (int)n, 0);
    if (r == SOCKET_ERROR) return WSAGetLastError() == WSAEWOULDBLOCK ? 0 : -1; return r; }
static int t_recv(void *c, unsigned char *b, size_t n) { (void)c; int r = recv(g_s, (char *)b, (int)n, 0);
    if (r == SOCKET_ERROR) return WSAGetLastError() == WSAEWOULDBLOCK ? 0 : -1; return r == 0 ? -1 : r; }
static void t_poll(void *c, uint32_t ms) { (void)c; fd_set r; FD_ZERO(&r); FD_SET(g_s, &r);
    struct timeval tv = {0, (long)ms * 1000}; select(0, &r, NULL, NULL, &tv); }
static uint32_t t_now(void) { return (uint32_t)GetTickCount(); }

static char *slurp(const char *path)
{
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    char *b = (char *)malloc((size_t)n + 1);
    if (fread(b, 1, (size_t)n, f) != (size_t)n) { fclose(f); free(b); return NULL; }
    b[n] = 0; fclose(f);
    return b;
}

int main(int argc, char **argv)
{
    if (argc != 7) { fprintf(stderr, "usage\n"); return 2; }
    mbedtls_platform_set_calloc_free(cnt_calloc, cnt_free);
    WSADATA w; WSAStartup(MAKEWORD(2, 2), &w);
    char *ca = slurp(argv[3]), *body = slurp(argv[6]);
    if (!ca || !body) { printf("{\"error\":\"files\"}\n"); return 2; }
    g_s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    struct sockaddr_in a; memset(&a, 0, sizeof a);
    a.sin_family = AF_INET; a.sin_port = htons((u_short)atoi(argv[2])); a.sin_addr.s_addr = inet_addr(argv[1]);
    if (connect(g_s, (struct sockaddr *)&a, sizeof a) != 0) { printf("{\"error\":\"connect\"}\n"); return 3; }
    u_long nb = 1; ioctlsocket(g_s, FIONBIO, &nb);
    bm_transport_t tr = {NULL, t_send, t_recv, t_poll, t_now};
    static bm_tls_t t;
    int ir = bm_tls_init(&t, ca, argv[4], &tr);
    size_t after_init = g_cur;
    uint32_t h0 = t_now();
    int hr = ir ? ir : bm_tls_handshake(&t, 15000);
    uint32_t hms = t_now() - h0;
    static char resp[2048];
    int status = 0;
    uint32_t p0 = t_now();
    if (!hr) status = bm_https_post(&t, argv[4], "/api/v1/device/telemetry", argv[5], body, strlen(body), resp,
                                    sizeof resp, 15000);
    uint32_t pms = t_now() - p0;
    int status2 = 0;
    if (!hr && status == 200) {   /* second request on the same keep-alive session */
        static char resp2[2048];
        status2 = bm_https_post(&t, argv[4], "/api/v1/device/telemetry", argv[5], body, strlen(body), resp2,
                                sizeof resp2, 15000);
    }
    bm_tls_close(&t);
    bm_tls_free(&t);
    for (char *q = resp; *q; q++) if (*q == '"' ) *q = '\'';
    printf("{\"init\":%d,\"handshake\":%d,\"verify_flags\":%lu,\"handshake_ms\":%lu,\"status\":%d,\"status_keepalive\":%d,"
           "\"post_ms\":%lu,\"heap_after_init\":%u,\"heap_peak\":%u,\"heap_leak_after_free\":%u,\"allocs\":%u,"
           "\"resp\":\"%.300s\"}\n", ir, hr, (unsigned long)t.verify_flags, (unsigned long)hms, status, status2,
           (unsigned long)pms, (unsigned)after_init, (unsigned)g_peak, (unsigned)g_cur, (unsigned)g_allocs, resp);
    closesocket(g_s);
    return 0;
}
