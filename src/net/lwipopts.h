/*
 * lwipopts.h - lwIP 2.2.1 configuration for the RW007 Wi-Fi NIC (docs/tls_selection.md).
 * NO_SYS = 1: the raw API is used only by the network task (single owner). The RW007
 * INT ISR never calls lwIP; it only notifies the task. IPv4 + ARP + DHCP + TCP, no DNS
 * (the backend is addressed by its LAN IP), no sockets/netconn.
 */
#ifndef BM_LWIPOPTS_H
#define BM_LWIPOPTS_H

#define NO_SYS                      1
#define SYS_LIGHTWEIGHT_PROT        0
#define LWIP_SOCKET                 0
#define LWIP_NETCONN                0
#define LWIP_IPV4                   1
#define LWIP_IPV6                   0
#define LWIP_ARP                    1
#define LWIP_ETHERNET               1
#define LWIP_ICMP                   1
#define LWIP_RAW                    0
#define LWIP_UDP                    1
#define LWIP_TCP                    1
#define LWIP_DHCP                   1
#define LWIP_DHCP_DOES_ACD_CHECK    0
#define LWIP_ACD                    0
#define LWIP_DNS                    0
#define LWIP_IGMP                   0
#define LWIP_NETIF_LINK_CALLBACK    1
#define LWIP_NETIF_STATUS_CALLBACK  1
#define LWIP_NETIF_HOSTNAME         1
#define LWIP_STATS                  0
#define LWIP_TIMERS                 1

#define MEM_ALIGNMENT               4
#define MEM_SIZE                    (10 * 1024)
#define MEMP_NUM_PBUF               16
#define MEMP_NUM_TCP_PCB            2
#define MEMP_NUM_TCP_SEG            16
#define MEMP_NUM_UDP_PCB            2
#define PBUF_POOL_SIZE              8
#define PBUF_POOL_BUFSIZE           1536

#define TCP_MSS                     1460
#define TCP_WND                     (4 * TCP_MSS)
#define TCP_SND_BUF                 (4 * TCP_MSS)
#define TCP_SND_QUEUELEN            (4 * TCP_SND_BUF / TCP_MSS)
#define LWIP_TCP_KEEPALIVE          1

#define LWIP_CHKSUM_ALGORITHM       3
#define LWIP_RAND()                 bm_net_rand()

#ifndef __ASSEMBLER__
#include <stdint.h>
uint32_t bm_net_rand(void);
#endif

#endif
