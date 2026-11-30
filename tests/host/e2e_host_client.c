// HOST TOOL: end-to-end driver (not a generic test_*.c unit test).
/*
 * e2e_host_client.c - firmware modules end to end on the host, against the real backend:
 *   bm_evq (retention) -> bm_json_telemetry -> tls_client (Mbed TLS 3.6.8, keep-alive)
 *   -> backend -> bm_json_parse_response -> bm_evq_confirm / acks_applied.
 * Commands on stdin, one JSON result line per command on stdout:
 *   cry     push a reading + a cry start event, POST, confirm stored records
 *   empty   POST with no new records, sending acks_applied from the previous response
 *   resend  re-POST the previous body verbatim (simulated lost response / retry)
 *   quit
 * Usage: e2e_host_client <ip> <port> <ca.pem> <host> <device-token>
 * Host evidence only (Windows sockets); the board uses lwIP for the same calls.
 */
#define _CRT_RAND_S
#include <winsock2.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>
#include "bm_core.h"
#include "mbedtls/platform.h"
#include "tls_client.h"

int mbedtls_hardware_poll(void *d, unsigned char *out, size_t len, size_t *olen)
{
    (void)d;
    for (size_t i = 0; i < len; i += 4) {
        unsigned int v;
        if (rand_s(&v)) return -1;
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

static bm_evq_t q;
static char body[3072], last_body[3072], resp[1024];
static uint32_t acks[8];
static int n_acks;
static uint32_t t0;

static int post(bm_tls_t *t, const char *host, const char *tok, const char *b, int len, bm_tel_response_t *r)
{
    int st = bm_https_post(t, host, "/api/v1/device/telemetry", tok, b, (size_t)len, resp, sizeof resp, 15000);
    memset(r, 0, sizeof *r);
    if (st == 200) bm_json_parse_response(resp, strlen(resp), r);
    return st;
}

int main(int argc, char **argv)
{
    if (argc != 6) return 2;
    WSADATA w; WSAStartup(MAKEWORD(2, 2), &w);
    char *ca = slurp(argv[3]);
    if (!ca) return 2;
    g_s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    struct sockaddr_in a; memset(&a, 0, sizeof a);
    a.sin_family = AF_INET; a.sin_port = htons((u_short)atoi(argv[2])); a.sin_addr.s_addr = inet_addr(argv[1]);
    if (connect(g_s, (struct sockaddr *)&a, sizeof a)) { printf("{\"error\":\"connect\"}\n"); return 3; }
    u_long nb = 1; ioctlsocket(g_s, FIONBIO, &nb);
    bm_transport_t tr = {NULL, t_send, t_recv, t_poll, t_now};
    static bm_tls_t t;
    if (bm_tls_init(&t, ca, argv[4], &tr) || bm_tls_handshake(&t, 15000)) { printf("{\"error\":\"tls\",\"code\":%d}\n", t.last_err); return 4; }
    bm_evq_init(&q);
    t0 = t_now();
    char cmd[32];
    int last_len = 0;
    while (fgets(cmd, sizeof cmd, stdin)) {
        cmd[strcspn(cmd, "\r\n")] = 0;
        if (!strcmp(cmd, "quit")) break;
        uint32_t up = t_now() - t0 + 1000;
        if (!strcmp(cmd, "cry")) {
            bm_record_t r; memset(&r, 0, sizeof r);
            r.kind = BM_REC_READING; r.uptime_ms = up - 500;
            r.u.r.temp_c = 27.5f; r.u.r.q_temp = BM_Q_OK; r.u.r.rh_pct = 60; r.u.r.q_rh = BM_Q_OK;
            r.u.r.q_light = BM_Q_STALE; r.u.r.q_prox = BM_Q_FAULT; r.u.r.q_imu = BM_Q_UNKNOWN;
            bm_evq_push(&q, &r);
            memset(&r, 0, sizeof r);
            r.kind = BM_REC_EVENT; r.uptime_ms = up - 200; r.u.e.type = BM_EV_CRY; r.u.e.state = BM_ST_START;
            r.u.e.has_conf = true; r.u.e.confidence = 0.93f;
            bm_evq_push(&q, &r);
        }
        if (!strcmp(cmd, "resend")) {
            memcpy(body, last_body, sizeof body);
        } else {
            bm_tel_header_t h = {.device_id = "rtspark-01", .boot_id = 777, .uptime_ms = up, .state = "alert",
                                 .fw = "e2e-host", .wifi_rssi = -50, .acks_applied = acks, .n_acks_applied = n_acks};
            uint16_t inc = 0;
            last_len = bm_json_telemetry(body, sizeof body, &h, &q, 24, &inc);
            memcpy(last_body, body, sizeof body);
        }
        bm_tel_response_t r;
        int st = post(&t, argv[4], argv[5], body, (int)strlen(body), &r);
        uint16_t removed = 0;
        if (st == 200 && r.has_stored_through && strcmp(cmd, "resend") != 0 && bm_evq_count(&q))
            removed = bm_evq_confirm(&q, bm_evq_at(&q, 0)->seq, r.stored_through);
        if (strcmp(cmd, "resend") != 0) n_acks = 0;
        for (int i = 0; i < r.n_acks && n_acks < 8; i++) acks[n_acks++] = r.ack_alert_id[i];
        printf("{\"cmd\":\"%s\",\"status\":%d,\"parsed\":%d,\"stored_through\":%ld,\"removed\":%u,\"evq\":%u,"
               "\"n_acks\":%d,\"ack_alert\":%lu,\"ack_seq\":%lu,\"body_len\":%d}\n", cmd, st, r.ok ? 1 : 0,
               r.has_stored_through ? (long)r.stored_through : -1L, removed, bm_evq_count(&q), r.n_acks,
               r.n_acks ? (unsigned long)r.ack_alert_id[0] : 0ul, r.n_acks ? (unsigned long)r.ack_event_seq[0] : 0ul,
               last_len);
        fflush(stdout);
    }
    bm_tls_close(&t);
    bm_tls_free(&t);
    closesocket(g_s);
    return 0;
}
