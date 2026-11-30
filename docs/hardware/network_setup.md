# Local network setup: provisioning and firewall proposal

Detected read-only on 2026-11-18 (`Get-NetIPConfiguration`):
| adapter | IPv4 | gateway | Windows network profile |
|---|---|---|---|
| Wi-Fi (MediaTek MT7921) | **192.168.0.104/24** | 192.168.0.1 | **Public** |
| Radmin VPN | 26.11.11.178/8 | 26.0.0.1 | Private (VPN — not the home LAN; not used) |

No credentials existed at that time (`secrets/`, `include/bm_secrets.h`, `backend/config.local.toml`
absent), so provisioning creates them; nothing is rotated. Re-running refuses to overwrite.

## 1. Provisioning (run by the user, in a VS Code terminal, from the project root)
```powershell
& ".\.venv\Scripts\python.exe" ".\tools\provision.py" --server-ip 192.168.0.104
```
It asks for the Wi-Fi network name (SSID) and password **in that terminal only** (the password
is hidden while typing). Use the router's **2.4 GHz** network name (the RW007 is 2.4 GHz only;
WPA2, password 8–32 characters). Never paste these into the AI chat. Output (all git-ignored):
`secrets/` (private CA, server certificate for 192.168.0.104, tokens), `backend/config.local.toml`,
`include/bm_secrets.h`, `android/app/src/main/res/raw/bm_ca.pem`.
Caveat: 192.168.0.104 is a DHCP lease. If the laptop's address changes, the board rejects the
server certificate (correct behaviour) and provisioning must be repeated, or the user may choose
to reserve the address in the router (router change = user decision).

## 2. Firewall proposal (NOT applied; needs explicit approval)
Problem: the home Wi-Fi is classified **Public**. A Private-only rule does not apply there, and
Windows' automatic "allow Python?" prompt would create a broad rule for every port.

Proposed, narrowest workable option:
1. Mark **this home Wi-Fi network** as **Private** (Settings → Network & internet → Wi-Fi →
   <home network> → Network profile type → Private). Security-relevant change on this laptop.
2. One inbound rule (elevated PowerShell), matching the process that actually listens (the venv's
   `python.exe` is a redirector that starts the base interpreter below), bound to the **Wi-Fi**
   adapter only (Radmin VPN excluded), the laptop's LAN address and the explicit home subnet:
```powershell
New-NetFirewallRule -DisplayName "BCA182 baby-monitor backend (TCP 8443, home Wi-Fi)" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8443 -LocalAddress 192.168.0.104 -RemoteAddress 192.168.0.0/24 -InterfaceAlias "Wi-Fi" -Profile Private -Program "$env:USERPROFILE\.platformio\python3\python.exe"
```
   Read-only verification afterwards:
   `Get-NetFirewallRule -DisplayName "BCA182*" | Format-List *; Get-NetFirewallRule -DisplayName "BCA182*" | Get-NetFirewallAddressFilter; Get-NetFirewallRule -DisplayName "BCA182*" | Get-NetFirewallInterfaceFilter`
3. When Windows shows its own "allow Python to communicate" dialog on first start of the backend,
   choose **Cancel** (do not create the broad automatic rule); the rule above is sufficient.
Scope: inbound TCP 8443 only; only on the adapter "Wi-Fi" (not "Radmin VPN"); only to 192.168.0.104;
only from 192.168.0.0/24; only while that network is Private; only for that interpreter. If the
laptop address or home subnet changes, the rule stops matching (fails closed) and is updated
together with re-provisioning. Residual risk: another script run by the same interpreter on port
8443 would also be reachable from the home subnet — none exists here.
**As configured (read-only check 2026-11-20):** the rule exists with exactly the filters above (Wi-Fi, local
192.168.0.104, remote 192.168.0.0/24, TCP 8443, that interpreter) but with **Profile = Public**, and the Wi-Fi
network is classified **Public** (after the router restart on 2026-11-19 Windows named it "<home Wi-Fi> 2", still Public).
The text above (Private) describes the original proposal, not the configured state. Effect: the rule matches on any
Public Wi-Fi network that gives this laptop 192.168.0.104 with a 192.168.0.0/24 peer — narrow, but wider than
"home network only". Changing it is the user's decision (no change made by Claude).
Removal after the project: `Remove-NetFirewallRule -DisplayName "BCA182 baby-monitor backend (TCP 8443, home Wi-Fi)"`
and, if wanted, set the Wi-Fi profile back to Public.
