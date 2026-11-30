# Acknowledge all update — Codex, 2026-11-21

Implemented in Android source and built; NOT installed on the phone yet.
Do not install while HW-09 capture is running. No phone, RT-Spark, backend or ML operations performed by this update.

- Sound detail: Acknowledge all applies only to its open crying alerts.
- Alerts detail: Acknowledge all applies to every open alert displayed on that page.
- Uses existing authenticated per-alert ack endpoint; no backend or firmware change.
- Reserves the current IDs on tap; later arrivals require another tap. Individual and bulk requests share in-flight state.
- Displays progress and partial failures. Retry sends only outstanding IDs; successful ones are not resent.
- Disabled with no actionable alerts or no API connection. History and alert records are retained.
- 32/32 JVM tests pass (5 new acknowledgement tests); lint: 0 errors, 0 warnings (SDK/dependency hints only).
- No real or synthetic alert acknowledgements were sent. Phone layout and installation remain to be verified.

APK: $env:USERPROFILE\Documents\PlatformIO\Projects\BCA182-Project1-Smart-Baby-Monitor\android\dist\ack_all_54ce34b1.apk
SHA-256: 54ce34b1c7fe288c8a15d8e6e233543dabf96998726c3d751b304c38d5cad0a0
