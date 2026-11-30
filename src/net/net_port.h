/* net_port.h - Wi-Fi + lwIP bring-up owned by the network task (see net_port.c). */
#ifndef BM_NET_PORT_H
#define BM_NET_PORT_H
#include <stdbool.h>
#include <stdint.h>
struct netif;

typedef enum { NET_DOWN = 0, NET_FAILED, NET_RADIO_READY, NET_LINK_LOST, NET_JOINED, NET_DHCP, NET_UP } net_state_t;

typedef struct {
    uint32_t tx_frames, rx_frames, tx_dropped, rx_dropped, join_attempts, disconnects, rng_errors, tls_alloc_failures;
    uint32_t module_resets, rejoin_no_join;   /* F6: hard resets after failed rejoins; link-ups without a JOIN */
} net_stats_t;
extern net_stats_t g_net_stats;

typedef struct {
    uint32_t attempts, ok, handshakes, handshake_failures, http_errors, last_handshake_ms, last_post_ms, last_verify_flags;
    int32_t last_error;
} net_https_stats_t;
extern net_https_stats_t g_https_stats;

/* Bring the link up (radio init on first call, WPA2 join, DHCP). Returns true when an IPv4
 * address is bound. Safe to call again after a link loss. */
bool net_bringup(const char *ssid, const char *pass, uint32_t timeout_ms);
/* Service RW007 + lwIP timers for up to wait_ms; detects disconnect events. */
void net_service(uint32_t wait_ms);
net_state_t net_state(void);
const struct netif *net_netif(void);
#endif
