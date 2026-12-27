# SarahAgent RDP Fleet Scaling Guide (5 -> 40–60 RDPs)

This folder standardizes every Windows Server 2022 RDP identically using a single `.env` configuration (`rdp_setup.env`) so you never fight per-RDP audio drift, wrong mic rankings, sample-rate mismatches, or scattered file paths.

---

## 1. Standard Golden Layout (Identical on Every RDP)
- **Install folder**: `C:\SarahAgent\`
  - `C:\SarahAgent\SarahAgent.exe` + `_internal\`
  - `C:\SarahAgent\config.json` (`wasapi_exclusive: false`, `audio_blocksize: 4096`)
  - `C:\SarahAgent\chrome_extension\` (`v1.2.5`, auto-loaded by Edge shortcut)
  - `C:\SarahAgent\v8\` (VB-Audio Virtual Cable + Hi-Fi Cable installers)
- **Desktop shortcuts**:
  - **`SarahAgent`**: launches `C:\SarahAgent\SarahAgent.exe` at **High CPU priority** (`start "" /high`)
  - **`VICIdial Edge (Sarah)`**: opens Edge with `--load-extension="C:\SarahAgent\chrome_extension"` -> `https://clientv85.tbsdialer.com/agc/vicidial.php`
- **Windows & Edge settings enforced automatically**:
  - `AudioEndpointBuilder` & `Audiosrv` = `Running` (`Automatic`)
  - `UserDuckingPreference = 3` (never attenuate calls)
  - Console `QuickEdit = 0` (clicking the terminal never pauses `SarahAgent.exe`)
  - All VB-Audio Playback & Recording endpoints locked to **`48000 Hz / 24-bit`** with `"Listen to this device"` **OFF**
  - **Default Playback** = `VB-Audio Virtual Cable` (`Speakers` / `CABLE Input` @ `80%`, unmuted)
  - **Default Recording** = `Hi-Fi Cable Output` (`@ 85%`, unmuted)
  - Windows Microphone Privacy = `Allow`
  - Edge Policies: `EfficiencyModeEnabled=0`, `SleepingTabsEnabled=0`, `IntensiveWakeUpThrottlingEnabled=0`, `AudioCaptureAllowed=1`
  - Edge `Default\Preferences`: `Hi-Fi Cable Output` ranked **#1**, `https://clientv85.tbsdialer.com:443,*` Allowed (`1`)

---

## 2. How to Provision a New Batch of RDPs (up to 40–60 RDPs)

### Step A — Enable SSH Access on Each New RDP (1 command)
Log into the new Windows RDP, open **PowerShell (Run as Administrator)**, and run:

```powershell
if ((Get-WindowsCapability -Online -Name OpenSSH.Server* | Select -First 1).State -ne 'Installed') { Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0 | Out-Null }; Start-Service sshd; Set-Service sshd -StartupType Automatic; Enable-NetFirewallRule -Name *ssh* -EA 0; if (!(Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -EA 0)) { New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'OpenSSH SSH' -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22 | Out-Null }; $k = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFrfNQIyZVrJ9c+nWCFBoOy2657Rclxfhiw6qYbS+O0T owais.gosha@gmail.com'; $ak = 'C:\ProgramData\ssh\administrators_authorized_keys'; $ex = if (Test-Path $ak) { Get-Content $ak -Raw } else { '' }; if (-not ($ex -like '*AAAAC3NzaC1lZDI1NTE5AAAAIFrfNQIyZVrJ9c+nWCFBoOy2657Rclxfhiw6qYbS+O0T*')) { $new = if ($ex) { $ex.TrimEnd("`r","`n") + "`r`n$k`r`n" } else { "$k`r`n" }; [System.IO.File]::WriteAllText($ak, $new, (New-Object System.Text.UTF8Encoding($false))) }; icacls.exe $ak /inheritance:r /grant "Administrators:F" /grant "SYSTEM:F" | Out-Null; $ip = (Invoke-RestMethod https://api.ipify.org -TimeoutSec 5).Trim(); "READY: ssh $env:USERNAME@$ip"
```

Add all printed IPs to `RDP_HOSTS=` inside `rdp_fleet\rdp_setup.env` (comma-separated).

### Step B — Provision All RDPs from Your Control PC
```powershell
powershell -ExecutionPolicy Bypass -File .\rdp_fleet\deploy_fleet.ps1 -Mode full
```
*(If a brand-new RDP says `REBOOT_REQUIRED=True` after installing VB-Audio drivers for the first time, reboot that RDP once, then verify with `-Mode verify`.)*

### Step C — Verify Every RDP in the Fleet
```powershell
powershell -ExecutionPolicy Bypass -File .\rdp_fleet\deploy_fleet.ps1 -Mode verify
```
Every healthy RDP reports:
- `Exe=True | Ext=True | Cfg=True`
- `AudioEndpointBuilder=Running, Audiosrv=Running`
- All endpoints `@ 48000Hz/24b`
- `LoopVirtual ... MaxSample=16001/32767`
- `LoopHiFi ... MaxSample=16001/32767`
- `EdgeMic: tbs=1 | rank=[Hi-Fi Cable Output (VB-Audio Hi-Fi Cable) > CABLE Output (VB-Audio Virtual Cable)]`

---

## 3. Updating RunPod URL Across 40–60 RDPs (10 Seconds)
Whenever you spin up a new RunPod GPU pod and get a new `wss://...trycloudflare.com/ws_call` URL:
1. Update `RUNPOD_WS_URL` and `RUNPOD_TTS_URL` in `rdp_fleet\rdp_setup.env`.
2. Run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\rdp_fleet\deploy_fleet.ps1 -Mode update-config
   ```
3. Restart `SarahAgent` on the RDPs.

---

## 4. Production Recommendations Before Scaling to 40–60 RDPs
- **Dedicated Calling RDPs**: Keep unrelated heavy CPU workloads (e.g., MT5 / Python bots) **off** calling RDPs — `4 vCPU / 8 GB RAM` runs WebRTC + SarahAgent cleanly when idle CPU is low.
- **Avoid Free Pinggy URLs**: Free Pinggy tunnels expire after 60 minutes (`getaddrinfo failed`); use Cloudflare Tunnel (`*.trycloudflare.com`), a paid/permanent tunnel domain, or direct SSH tunnels.
- **VM Snapshot (Fastest for 40–60 RDPs)**: Once one RDP passes `-Mode verify`, clone/snapshot that VM image in your VPS provider so new RDPs start pre-provisioned — then only run `-Mode update-config` when RunPod URLs change.
