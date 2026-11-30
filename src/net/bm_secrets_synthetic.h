/* SYNTHETIC placeholder credentials for compile/size checks (env:netcheck) ONLY.
 * Not usable: invalid SSID/password/token, documentation-range IP (RFC 5737), and a
 * CA string that is not a certificate (bm_tls_init fails closed). Never uploaded. */
#ifndef BM_SECRETS_SYNTHETIC_H
#define BM_SECRETS_SYNTHETIC_H
#define BM_DEVICE_ID      "rtspark-01"
#define BM_DEVICE_TOKEN   "SYNTHETIC-NOT-A-TOKEN"
#define BM_WIFI_SSID      "SYNTHETIC-NO-SSID"
#define BM_WIFI_PASS      "SYNTHETIC-NO-PASS"
#define BM_SERVER_IP      "192.0.2.1"
#define BM_SERVER_PORT    8443
#define BM_CA_PEM         "-----BEGIN CERTIFICATE-----\nSYNTHETIC\n-----END CERTIFICATE-----\n"
#endif
