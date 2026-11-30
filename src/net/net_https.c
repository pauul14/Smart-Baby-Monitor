/*
 * net_https.c - telemetry POST over HTTPS on the board: lwIP raw TCP as the byte
 * transport for src/net/tls_client.c (the same TLS/HTTP code that the host test
 * exercises against the real backend).
 *
 * Connection policy: one keep-alive TLS session to BM_SERVER_IP:BM_SERVER_PORT.
 * Any TCP/TLS error closes it; the next report period reconnects (TCP + full
 * handshake). Wi-Fi loss is handled by net_bringup() on the next call.
 * Credentials: include/bm_secrets.h (git-ignored, tools/provision.py).
 */
#include "net_port.h"
#include "bsp.h"
#include "tls_client.h"
#include "lwip/ip_addr.h"
#include "lwip/tcp.h"
#include <string.h>

#if defined(BM_SECRETS_SYNTHETIC)
#include "bm_secrets_synthetic.h"       /* compile/size check only (env:netcheck) */
#define HAVE_SECRETS 1
#elif defined(__has_include)
#if __has_include("bm_secrets.h")
#include "bm_secrets.h"
#define HAVE_SECRETS 1
#endif
#endif

net_https_stats_t g_https_stats;

#ifdef HAVE_SECRETS
#define RX_RING 4096u
static struct tcp_pcb *s_pcb;
static uint8_t s_rx[RX_RING];
static uint32_t s_rx_head, s_rx_tail;          /* bytes [tail, head) are pending */
static volatile int s_tcp_state;               /* 0 idle, 1 connecting, 2 connected, -1 error/closed */
static bm_tls_t s_tls;
static bool s_tls_ready;

static err_t on_recv(void *arg, struct tcp_pcb *pcb, struct pbuf *p, err_t err)
{
    (void)arg;
    if (!p || err != ERR_OK) { s_tcp_state = -1; if (p) pbuf_free(p); return ERR_OK; }
    uint32_t space = RX_RING - (s_rx_head - s_rx_tail);
    if (p->tot_len > space) return ERR_MEM;     /* lwIP keeps the pbuf and retries later */
    for (struct pbuf *q = p; q; q = q->next) {
        for (u16_t i = 0; i < q->len; i++) s_rx[(s_rx_head++) % RX_RING] = ((uint8_t *)q->payload)[i];
    }
    tcp_recved(pcb, p->tot_len);
    pbuf_free(p);
    return ERR_OK;
}

static void on_err(void *arg, err_t err) { (void)arg; (void)err; s_pcb = NULL; s_tcp_state = -1; }

static err_t on_connected(void *arg, struct tcp_pcb *pcb, err_t err)
{
    (void)arg; (void)pcb;
    s_tcp_state = err == ERR_OK ? 2 : -1;
    return ERR_OK;
}

static int t_send(void *c, const unsigned char *b, size_t n)
{
    (void)c;
    if (s_tcp_state != 2 || !s_pcb) return -1;
    u16_t room = tcp_sndbuf(s_pcb);
    if (room == 0) return 0;
    if (n > room) n = room;
    if (tcp_write(s_pcb, b, (u16_t)n, TCP_WRITE_FLAG_COPY) != ERR_OK) return 0;
    tcp_output(s_pcb);
    return (int)n;
}

static int t_recv(void *c, unsigned char *b, size_t n)
{
    (void)c;
    uint32_t avail = s_rx_head - s_rx_tail;
    if (!avail) return s_tcp_state == 2 ? 0 : -1;
    if (n > avail) n = avail;
    for (size_t i = 0; i < n; i++) b[i] = s_rx[(s_rx_tail++) % RX_RING];
    return (int)n;
}

static void t_poll(void *c, uint32_t ms) { (void)c; net_service(ms); }

static void tcp_drop(void)
{
    if (s_pcb) {
        tcp_arg(s_pcb, NULL);
        tcp_recv(s_pcb, NULL);
        tcp_err(s_pcb, NULL);
        if (tcp_close(s_pcb) != ERR_OK) tcp_abort(s_pcb);
        s_pcb = NULL;
    }
    s_tcp_state = 0;
    s_rx_head = s_rx_tail = 0;
}

static bool tcp_open(const char *ip, uint16_t port, uint32_t timeout_ms)
{
    ip_addr_t a;
    if (!ipaddr_aton(ip, &a)) return false;
    tcp_drop();
    s_pcb = tcp_new();
    if (!s_pcb) return false;
    tcp_recv(s_pcb, on_recv);
    tcp_err(s_pcb, on_err);
    s_tcp_state = 1;
    if (tcp_connect(s_pcb, &a, port, on_connected) != ERR_OK) { tcp_drop(); return false; }
    uint32_t t0 = bm_time_ms();
    while (s_tcp_state == 1 && (uint32_t)(bm_time_ms() - t0) < timeout_ms) net_service(20);
    if (s_tcp_state != 2) { tcp_drop(); return false; }
    return true;
}

/* Returns the response body length (HTTP 200) or a negative error. */
int net_post_telemetry(const char *body, int len, char *resp, int resp_cap)
{
    g_https_stats.attempts++;
    if (net_state() != NET_UP && !net_bringup(BM_WIFI_SSID, BM_WIFI_PASS, 30000)) {
        g_https_stats.last_error = -3001;
        return -3001;
    }
    if (!s_tls_ready) {
        static const bm_transport_t tr = {NULL, t_send, t_recv, t_poll, bm_time_ms};
        static const char ca[] = BM_CA_PEM;
        if (bm_tls_init(&s_tls, ca, BM_SERVER_IP, &tr) != 0) { g_https_stats.last_error = s_tls.last_err; return -3002; }
        s_tls_ready = true;
    }
    if (!s_tls.connected) {
        bm_tls_close(&s_tls);                      /* session reset for a fresh handshake */
        if (!tcp_open(BM_SERVER_IP, BM_SERVER_PORT, 10000)) { g_https_stats.last_error = -3003; return -3003; }
        uint32_t t0 = bm_time_ms();
        int r = bm_tls_handshake(&s_tls, 20000);
        g_https_stats.last_handshake_ms = bm_time_ms() - t0;
        if (r) {
            g_https_stats.handshake_failures++;
            g_https_stats.last_error = r;
            g_https_stats.last_verify_flags = s_tls.verify_flags;
            tcp_drop();
            return -3004;
        }
        g_https_stats.handshakes++;
    }
    uint32_t t1 = bm_time_ms();
    int status = bm_https_post(&s_tls, BM_SERVER_IP, "/api/v1/device/telemetry", BM_DEVICE_TOKEN, body, (size_t)len,
                               resp, (size_t)resp_cap, 15000);
    g_https_stats.last_post_ms = bm_time_ms() - t1;
    if (!s_tls.connected) tcp_drop();
    if (status != 200) {
        g_https_stats.last_error = status;
        g_https_stats.http_errors++;
        return status < 0 ? status : -status;
    }
    g_https_stats.ok++;
    return (int)strlen(resp);
}

#else  /* not provisioned */
int net_post_telemetry(const char *body, int len, char *resp, int resp_cap)
{
    (void)body; (void)len; (void)resp; (void)resp_cap;
    g_https_stats.last_error = -3000;
    return -3000;
}
#endif
