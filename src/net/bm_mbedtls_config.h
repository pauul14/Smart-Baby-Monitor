/*
 * bm_mbedtls_config.h - Mbed TLS 3.6.8 LTS configuration (MBEDTLS_CONFIG_FILE).
 * Selected per docs/tls_selection.md. Minimal TLS 1.2 client:
 *   ECDHE-ECDSA-AES128-GCM-SHA256, secp256r1, X.509 chain + host (SAN) check
 *   against one pinned CA (PEM), extended master secret, no session tickets,
 *   no TLS 1.3, no PSA, no file system, no sockets layer, no time.
 * No MBEDTLS_HAVE_TIME: certificate validity dates are NOT checked (the board has
 * no trusted clock before it talks to the server) - documented limitation; chain
 * and host-name/IP checks remain mandatory (MBEDTLS_SSL_VERIFY_REQUIRED).
 * Entropy: mbedtls_hardware_poll() - STM32 TRNG on the board (src/net/net_port.c),
 * Windows rand_s() in the host test. Memory: platform calloc/free (FreeRTOS heap on the board).
 */
#ifndef BM_MBEDTLS_CONFIG_H
#define BM_MBEDTLS_CONFIG_H

/* platform */
#define MBEDTLS_PLATFORM_C
#define MBEDTLS_PLATFORM_MEMORY
#define MBEDTLS_NO_PLATFORM_ENTROPY
#define MBEDTLS_ENTROPY_HARDWARE_ALT     /* board: STM32 RNG; host tests: OS CSPRNG (rand_s) */

/* crypto primitives */
#define MBEDTLS_AES_C
#define MBEDTLS_AES_ROM_TABLES
#define MBEDTLS_AES_FEWER_TABLES
#define MBEDTLS_GCM_C
#define MBEDTLS_CIPHER_C
#define MBEDTLS_MD_C
#define MBEDTLS_SHA256_C
#define MBEDTLS_BIGNUM_C
#define MBEDTLS_ECP_C
#define MBEDTLS_ECP_DP_SECP256R1_ENABLED
#define MBEDTLS_ECP_NIST_OPTIM
#define MBEDTLS_ECDH_C
#define MBEDTLS_ECDSA_C
#define MBEDTLS_ENTROPY_C
#define MBEDTLS_CTR_DRBG_C

/* certificates */
#define MBEDTLS_ASN1_PARSE_C
#define MBEDTLS_ASN1_WRITE_C
#define MBEDTLS_OID_C
#define MBEDTLS_PK_C
#define MBEDTLS_PK_PARSE_C
#define MBEDTLS_X509_USE_C
#define MBEDTLS_X509_CRT_PARSE_C
#define MBEDTLS_PEM_PARSE_C
#define MBEDTLS_BASE64_C

/* TLS */
#define MBEDTLS_SSL_TLS_C
#define MBEDTLS_SSL_CLI_C
#define MBEDTLS_SSL_PROTO_TLS1_2
#define MBEDTLS_KEY_EXCHANGE_ECDHE_ECDSA_ENABLED
#define MBEDTLS_SSL_EXTENDED_MASTER_SECRET
#define MBEDTLS_SSL_SERVER_NAME_INDICATION
#define MBEDTLS_SSL_IN_CONTENT_LEN   4096   /* server records are small (handshake < 1 KB cert, JSON < 1 KB) */
#define MBEDTLS_SSL_OUT_CONTENT_LEN  2048   /* larger bodies are split into several records */
#define MBEDTLS_SSL_CIPHERSUITES MBEDTLS_TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256

#endif
