# Exact build environment (recorded 2026-11-18 on the development laptop)

| component | version | source / licence |
|---|---|---|
| OS | Windows 11 Home 10.0.26200 | — |
| VS Code | 1.146.0 | — |
| PlatformIO Core | 6.2.0 | Apache-2.0 |
| PlatformIO platform `ststm32` | 19.7.1 (pinned in `platformio.ini`) | Apache-2.0 |
| `framework-stm32cubef4` | 1.28.1 (HAL driver 1.8.3) | BSD-3-Clause (ST) |
| `toolchain-gccarmnoneeabi` | 1.70201.0 = GNU Arm Embedded 7-2017-q4-major (GCC 7.2.1) | GPL (toolchain); newlib-nano |
| `tool-openocd` | 3.1200.7 = xPack OpenOCD 0.12.0+dev | GPL-2.0 |
| `tool-cppcheck` | 1.21100.230717 = Cppcheck 2.11 | GPL-3.0 |
| `toolchain-gccmingw32` (host C tests) | GCC 5.1.0 (MinGW-W64 i686) | GPL |
| FreeRTOS kernel | V10.3.1 (from Cube 1.28.1), vendored in `lib/FreeRTOS-Kernel` | MIT |
| lwIP | 2.2.1 (STABLE-2_2_1_RELEASE, vendored in `lib/lwip`; NO_SYS) | BSD-3-Clause |
| Mbed TLS | 3.6.8 LTS (vendored in `lib/mbedtls`; LTS support to 2027-03-28; `docs/tls_selection.md`) | Apache-2.0 |
| Python (tools/backend) | 3.11.7 (PlatformIO's bundled interpreter, used to create `.venv`) | PSF |
| pyserial | 3.5 (PlatformIO penv, hardware tools) | BSD-3-Clause |
| Python packages (backend + ML, one `.venv`) | exact pins in `backend/requirements.txt` (FastAPI 0.115.6, uvicorn 0.32.1, pydantic 2.10.4, httpx 0.28.1, pytest 8.3.4, cryptography 44.0.0, numpy 2.1.3, scipy 1.14.1, scikit-learn 1.5.2, soundfile 0.12.1) | MIT/BSD/Apache |
| Git | 2.55.0.windows.5 | GPL-2.0 |
| Android Studio (tools only, in ignored `.tools/`) | Rabbit 2 2026.2.2.8; its bundled JBR OpenJDK 25 is the build JDK | Apache-2.0 / GPL-2.0+CE |
| Android SDK (ignored `.tools/sdk`, user-approved 2026-11-18) | platform-tools 37.0.1, platforms;android-36 r02, build-tools 36.1.0 | Android SDK licence |
| Gradle / AGP | Gradle 9.9.1 (wrapper committed: `android/gradlew*`, `gradle/wrapper/`); AGP 9.5.1 with built-in Kotlin | Apache-2.0 |
| Android libraries | androidx.core:core-ktx 1.18.0 (newest with minCompileSdk 36), appcompat 1.8.0, material 1.14.0, lifecycle-runtime-ktx 2.11.0, kotlinx-coroutines-android 1.11.0; tests junit 4.13.2, org.json 20260814 | Apache-2.0 / EPL-1.0 / JSON |

## Reproducible setup

```powershell
# from the project root, PowerShell
$pio = "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe"
$py0 = "$env:USERPROFILE\.platformio\penv\Scripts\python.exe"
& $py0 -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements.txt
& $pio run -e proof                       # firmware build (no hardware needed)
.venv\Scripts\python tools\run_offline_checks.py   # every offline check -> evidence\offline\
```
