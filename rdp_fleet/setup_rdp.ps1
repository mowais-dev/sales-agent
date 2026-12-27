param(
    [string]$EnvPath = "",
    [string]$ZipPath = "C:\SarahAgent_Setup.zip",
    [string]$InstallDir = "C:\SarahAgent",
    [string]$LaravelUrl = "https://sales-agent.developers.ink",
    [string]$RunpodWsUrl = "wss://boss-dishes-coordinate-brings.trycloudflare.com/ws_call",
    [string]$RunpodTtsUrl = "https://boss-dishes-coordinate-brings.trycloudflare.com/tts",
    [string]$DefaultBotId = "720491",
    [int]$VicidialPort = 8765,
    [int]$AudioBlocksize = 4096,
    [string]$DialerUrl = "https://clientv85.tbsdialer.com/agc/vicidial.php",
    [string]$SetupZipUrl = "",
    [switch]$UpdateConfigOnly,
    [switch]$VerifyOnly
)

$ErrorActionPreference = "Continue"

# 1. Load overrides from .env file if present
if ($EnvPath -and (Test-Path $EnvPath)) {
    Get-Content $EnvPath | ForEach-Object {
        $line = $_.Trim()
        if (-not $line -or $line.StartsWith("#") -or -not $line.Contains("=")) { return }
        $idx = $line.IndexOf("=")
        $k = $line.Substring(0, $idx).Trim()
        $v = $line.Substring($idx + 1).Trim()
        switch ($k) {
            "INSTALL_DIR"      { if ($v) { $InstallDir = $v } }
            "LARAVEL_URL"      { if ($v) { $LaravelUrl = $v } }
            "RUNPOD_WS_URL"    { if ($v) { $RunpodWsUrl = $v } }
            "RUNPOD_TTS_URL"   { if ($v) { $RunpodTtsUrl = $v } }
            "DEFAULT_BOT_ID"   { if ($v) { $DefaultBotId = $v } }
            "VICIDIAL_PORT"    { if ($v) { $VicidialPort = [int]$v } }
            "AUDIO_BLOCKSIZE"  { if ($v) { $AudioBlocksize = [int]$v } }
            "DIALER_URL"       { if ($v) { $DialerUrl = $v } }
            "SETUP_ZIP_URL"    { if ($v) { $SetupZipUrl = $v } }
        }
    }
}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Write-CleanConfig {
    if (-not (Test-Path $InstallDir)) { New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null }
    $cfgObj = [ordered]@{
        laravel_url      = $LaravelUrl
        runpod_ws_url    = $RunpodWsUrl
        runpod_tts_url   = $RunpodTtsUrl
        default_bot_id   = "$DefaultBotId"
        vicidial_port    = $VicidialPort
        auto_ssh_tunnel  = $false
        wasapi_exclusive = $false
        audio_blocksize  = $AudioBlocksize
    }
    $cfgJson = ($cfgObj | ConvertTo-Json -Depth 4) + "`r`n"
    [System.IO.File]::WriteAllText((Join-Path $InstallDir "config.json"), $cfgJson, $utf8NoBom)
}

if ($UpdateConfigOnly) {
    Write-CleanConfig
    Write-Host "[OK] Updated $(Join-Path $InstallDir 'config.json') -> $RunpodWsUrl (blocksize=$AudioBlocksize)"
    exit 0
}

# COM & WinMM Audio Helpers (Loopback Test + SetDefaultEndpoint + Volume/Mute)
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using System.Threading;
public class RdpAudioUtil {
    [ComImport, Guid("870af99c-171d-4f9e-af0d-e63df40c2bc9")] class CPolicyConfig {}
    [Guid("f8679f50-850a-41cf-9c72-430f290290c8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IPolicyConfig {
        int _0();
        [PreserveSig] int GetDeviceFormat([MarshalAs(UnmanagedType.LPWStr)] string id, int def, out IntPtr ppFormat);
        int _2();
        [PreserveSig] int SetDeviceFormat([MarshalAs(UnmanagedType.LPWStr)] string id, IntPtr pEndFmt, IntPtr pMixFmt);
        int _4(); int _5(); int _6(); int _7(); int _8(); int _9();
        [PreserveSig] int SetDefaultEndpoint([MarshalAs(UnmanagedType.LPWStr)] string wszDeviceId, int role);
    }
    public static int SetDefaultAllRoles(string id) {
        var pc = (IPolicyConfig)new CPolicyConfig();
        return pc.SetDefaultEndpoint(id, 0) | pc.SetDefaultEndpoint(id, 1) | pc.SetDefaultEndpoint(id, 2);
    }
    public static int CopyDeviceFormat(string srcId, string dstId) {
        var pc = (IPolicyConfig)new CPolicyConfig();
        IntPtr p = IntPtr.Zero;
        int rg = pc.GetDeviceFormat(srcId, 1, out p);
        if (rg != 0 || p == IntPtr.Zero) return rg != 0 ? rg : -1;
        int rs = pc.SetDeviceFormat(dstId, p, p);
        Marshal.FreeCoTaskMem(p);
        return rs;
    }

    [Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IE { [PreserveSig] int E(int f, int s, out IC c); }
    [Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IC { [PreserveSig] int N(out uint n); [PreserveSig] int I(uint i, out ID d); }
    [Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface ID { [PreserveSig] int A(ref Guid i, int c, IntPtr p, [MarshalAs(UnmanagedType.IUnknown)] out object o); int _1(); [PreserveSig] int I([MarshalAs(UnmanagedType.LPWStr)] out string s); }
    [Guid("5CDF2C82-841E-4546-9722-0CF74078229A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IV { int _0(); int _1(); int _2(); [PreserveSig] int SetMasterVolumeLevelScalar(float level, ref Guid ctx); int _4(); int _5(); [PreserveSig] int GetMasterVolumeLevelScalar(out float level); int _7(); int _8(); int _9(); int _10(); [PreserveSig] int SetMute(bool bMute, ref Guid ctx); [PreserveSig] int GetMute(out bool bMute); }
    [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class CE {}

    public static void SetVolUnmute(string targetGuid, float level) {
        var e = (IE)new CE();
        Guid g = new Guid("5CDF2C82-841E-4546-9722-0CF74078229A");
        Guid ctx = Guid.Empty;
        for (int f = 0; f <= 1; f++) {
            IC col; e.E(f, 1, out col); uint cnt = 0; col.N(out cnt);
            for (uint i = 0; i < cnt; i++) {
                ID d; col.I(i, out d); string id; d.I(out id);
                if (id.IndexOf(targetGuid, StringComparison.OrdinalIgnoreCase) >= 0) {
                    object o; d.A(ref g, 23, IntPtr.Zero, out o);
                    var v = (IV)o;
                    v.SetMute(false, ref ctx);
                    v.SetMasterVolumeLevelScalar(level, ref ctx);
                }
            }
        }
    }

    [StructLayout(LayoutKind.Sequential)] struct WF { public ushort fmt, ch; public uint sr, avg; public ushort blk, bps, cb; }
    [StructLayout(LayoutKind.Sequential)] struct WH { public IntPtr data; public uint len, rec, user, flags, loops; public IntPtr next, res; }
    [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Auto)] struct WC { public ushort mid, pid; public uint ver; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string name; public uint fmts; public ushort ch, res; public uint sup; }
    [DllImport("winmm.dll")] static extern int waveOutGetNumDevs();
    [DllImport("winmm.dll", CharSet=CharSet.Auto)] static extern int waveOutGetDevCaps(uint id, out WC c, int sz);
    [DllImport("winmm.dll")] static extern int waveOutOpen(out IntPtr h, uint id, ref WF wf, IntPtr cb, IntPtr inst, uint fl);
    [DllImport("winmm.dll")] static extern int waveOutPrepareHeader(IntPtr h, ref WH wh, int sz);
    [DllImport("winmm.dll")] static extern int waveOutWrite(IntPtr h, ref WH wh, int sz);
    [DllImport("winmm.dll")] static extern int waveOutClose(IntPtr h);
    [DllImport("winmm.dll")] static extern int waveInGetNumDevs();
    [DllImport("winmm.dll", CharSet=CharSet.Auto)] static extern int waveInGetDevCaps(uint id, out WC c, int sz);
    [DllImport("winmm.dll")] static extern int waveInOpen(out IntPtr h, uint id, ref WF wf, IntPtr cb, IntPtr inst, uint fl);
    [DllImport("winmm.dll")] static extern int waveInPrepareHeader(IntPtr h, ref WH wh, int sz);
    [DllImport("winmm.dll")] static extern int waveInAddBuffer(IntPtr h, ref WH wh, int sz);
    [DllImport("winmm.dll")] static extern int waveInStart(IntPtr h);
    [DllImport("winmm.dll")] static extern int waveInStop(IntPtr h);
    [DllImport("winmm.dll")] static extern int waveInClose(IntPtr h);

    public static string TestLoop(string playSub, string recSub) {
        uint pid = 9999, rid = 9999; string pn = "", rn = ""; WC c;
        for (uint i = 0; i < waveOutGetNumDevs(); i++) { waveOutGetDevCaps(i, out c, Marshal.SizeOf(typeof(WC))); if (c.name.Contains(playSub)) { pid = i; pn = c.name; break; } }
        for (uint i = 0; i < waveInGetNumDevs(); i++) { waveInGetDevCaps(i, out c, Marshal.SizeOf(typeof(WC))); if (c.name.Contains(recSub)) { rid = i; rn = c.name; break; } }
        if (pid == 9999 || rid == 9999) return "MISSING pid=" + pid + " rid=" + rid;
        var wf = new WF { fmt = 1, ch = 2, sr = 48000, bps = 16, blk = 4, avg = 192000 };
        IntPtr ho, hi;
        int ro = waveOutOpen(out ho, pid, ref wf, IntPtr.Zero, IntPtr.Zero, 0);
        int ri = waveInOpen(out hi, rid, ref wf, IntPtr.Zero, IntPtr.Zero, 0);
        if (ro != 0 || ri != 0) return "OPEN_ERR out=" + ro + " in=" + ri;
        short[] ob = new short[48000 * 2], ib = new short[48000 * 2];
        for (int i = 0; i < 48000; i++) { short v = (short)(16000 * Math.Sin(2 * Math.PI * 440 * i / 48000.0)); ob[2 * i] = v; ob[2 * i + 1] = v; }
        GCHandle go = GCHandle.Alloc(ob, GCHandleType.Pinned), gi = GCHandle.Alloc(ib, GCHandleType.Pinned);
        var who = new WH { data = go.AddrOfPinnedObject(), len = (uint)(ob.Length * 2) };
        var whi = new WH { data = gi.AddrOfPinnedObject(), len = (uint)(ib.Length * 2) };
        waveInPrepareHeader(hi, ref whi, Marshal.SizeOf(typeof(WH)));
        waveInAddBuffer(hi, ref whi, Marshal.SizeOf(typeof(WH)));
        waveInStart(hi);
        waveOutPrepareHeader(ho, ref who, Marshal.SizeOf(typeof(WH)));
        waveOutWrite(ho, ref who, Marshal.SizeOf(typeof(WH)));
        Thread.Sleep(750);
        waveInStop(hi); waveInClose(hi); waveOutClose(ho);
        short maxAbs = 0; for (int i = 0; i < ib.Length; i++) { short a = ib[i] < 0 ? (short)-ib[i] : ib[i]; if (a > maxAbs) maxAbs = a; }
        go.Free(); gi.Free();
        return pn + " -> " + rn + " MaxSample=" + maxAbs + "/32767";
    }
}
"@

function Show-Audit {
    $ip = try { (Invoke-RestMethod https://api.ipify.org -TimeoutSec 5).Trim() } catch { "unknown" }
    $svcs = (Get-Service AudioEndpointBuilder, Audiosrv -EA 0 | ForEach-Object { "$($_.Name)=$($_.Status)" }) -join ", "
    $devs = (Get-CimInstance Win32_SoundDevice -EA 0 | ForEach-Object { "$($_.Name)=$($_.Status)" }) -join ", "
    $exeOk = Test-Path (Join-Path $InstallDir "SarahAgent.exe")
    $extOk = Test-Path (Join-Path $InstallDir "chrome_extension\manifest.json")
    $cfgOk = Test-Path (Join-Path $InstallDir "config.json")
    "=== VERIFY RDP $ip ==="
    "InstallDir=$InstallDir | Exe=$exeOk | Ext=$extOk | Cfg=$cfgOk"
    "Services: $svcs | SoundDevs: $devs"
    @('Render','Capture') | ForEach-Object {
        $fl = $_
        Get-ChildItem "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\$fl" -EA 0 | ForEach-Object {
            $k = Get-ItemProperty $_.PSPath -EA 0
            if ($k.DeviceState -eq 1) {
                $p = Get-ItemProperty "$($_.PSPath)\Properties" -EA 0
                $fmt = $p.'{f19f064d-082c-4e27-bc73-6882a1bb8e4c},0'
                $hz = if ($fmt -and $fmt.Length -ge 24) { [BitConverter]::ToInt32($fmt, 12) } else { 0 }
                $bits = if ($fmt -and $fmt.Length -ge 24) { [BitConverter]::ToInt16($fmt, 22) } else { 0 }
                "  $fl : $($p.'{a45c254e-df1c-4efd-8020-67d146a850e0},2') ($($p.'{b3f8fa53-0004-438e-9003-51a46e139bfc},6')) @ ${hz}Hz/${bits}b"
            }
        }
    }
    "LoopVirtual: " + [RdpAudioUtil]::TestLoop("VB-Audio Virtual", "CABLE Output")
    "LoopHiFi   : " + [RdpAudioUtil]::TestLoop("Hi-Fi", "Hi-Fi Cable Output")
    $pref = "$env:LOCALAPPDATA\Microsoft\Edge\User Data\Default\Preferences"
    if (Test-Path $pref) {
        $j = Get-Content $pref -Raw | ConvertFrom-Json
        "EdgeMic: tbs=$($j.profile.content_settings.exceptions.media_stream_mic.'https://clientv85.tbsdialer.com:443,*'.setting) | rank=[$(($j.media.audio_input.user_preference_ranking) -join ' > ')]"
    }
}

if ($VerifyOnly) {
    Show-Audit
    exit 0
}

Write-Host "=== [1/6] Stopping SarahAgent & Cleaning Old Copies ==="
Stop-Process -Name SarahAgent -Force -EA 0
Start-Sleep -Milliseconds 500
$oldDirs = @(
    "C:\Users\Administrator\Desktop\SarahAgent",
    "C:\Users\Administrator\Desktop\SarahAgent_v2.6_RDP",
    "C:\Users\Administrator\Desktop\chrome_extension",
    "C:\Users\Administrator\Desktop\v8",
    "C:\Users\Administrator\Downloads\SarahAgent_Complete_Setup",
    "C:\Users\Administrator\Downloads\SarahAgent_v2.6_and_Extension_v1.2.5",
    "C:\Users\Administrator\Downloads\SarahAgent_v2.6_Setup_Ext_v1.2.5_v8"
)
foreach ($d in $oldDirs) {
    if ((Test-Path $d) -and ($d.TrimEnd('\') -ne $InstallDir.TrimEnd('\'))) {
        Remove-Item $d -Recurse -Force -EA 0
    }
}
Get-ChildItem "C:\Users\Administrator\Desktop","C:\Users\Administrator\Downloads" -Filter "*SarahAgent*.zip" -EA 0 | Remove-Item -Force -EA 0
Get-ChildItem "C:\Users\Administrator\Desktop","C:\Users\Administrator\Downloads" -Filter "chrome_extension*.zip" -EA 0 | Remove-Item -Force -EA 0

Write-Host "=== [2/6] Deploying Standardized Files to $InstallDir ==="
if (-not (Test-Path $ZipPath) -and $SetupZipUrl) {
    Write-Host "Downloading setup zip from $SetupZipUrl..."
    (New-Object System.Net.WebClient).DownloadFile($SetupZipUrl, $ZipPath)
}
if (-not (Test-Path $ZipPath)) {
    throw "Setup zip not found at $ZipPath"
}
$stage = "C:\SarahAgent_Stage"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force -EA 0 }
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::ExtractToDirectory($ZipPath, $stage)

if (Test-Path $InstallDir) {
    Get-ChildItem $InstallDir -EA 0 | Remove-Item -Recurse -Force -EA 0
} else {
    New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
}
Get-ChildItem (Join-Path $stage "SarahAgent") | Move-Item -Destination $InstallDir -Force
if (Test-Path (Join-Path $stage "chrome_extension")) {
    Move-Item (Join-Path $stage "chrome_extension") -Destination (Join-Path $InstallDir "chrome_extension") -Force
}
if (Test-Path (Join-Path $stage "v8")) {
    Move-Item (Join-Path $stage "v8") -Destination (Join-Path $InstallDir "v8") -Force
}
Remove-Item $stage -Recurse -Force -EA 0
Write-CleanConfig

Write-Host "=== [3/6] Enabling Windows Audio Services, QuickEdit=0, Privacy & Ducking ==="
Set-Service AudioEndpointBuilder -StartupType Automatic
Set-Service Audiosrv -StartupType Automatic
Start-Service AudioEndpointBuilder
Start-Service Audiosrv

New-Item "HKCU:\Software\Microsoft\Multimedia\Audio" -Force | Out-Null
Set-ItemProperty "HKCU:\Software\Microsoft\Multimedia\Audio" -Name "UserDuckingPreference" -Type DWord -Value 3
New-Item "HKCU:\Console" -Force | Out-Null
Set-ItemProperty "HKCU:\Console" -Name "QuickEdit" -Type DWord -Value 0
Get-ChildItem "HKCU:\Console" -EA 0 | ForEach-Object { Set-ItemProperty $_.PSPath -Name "QuickEdit" -Type DWord -Value 0 -EA 0 }

@("HKCU:\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone",
  "HKCU:\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone\NonPackaged",
  "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone") | ForEach-Object {
    New-Item $_ -Force | Out-Null
    Set-ItemProperty $_ -Name "Value" -Value "Allow"
}

Write-Host "=== [4/6] Checking & Installing VB-Audio Virtual + Hi-Fi Cable ==="
$needReboot = $false
$sndNames = (Get-CimInstance Win32_SoundDevice -EA 0 | ForEach-Object { $_.Name }) -join " | "
$vbcSetup = Join-Path $InstallDir "v8\VBCABLE_Driver_Pack45\VBCABLE_Setup_x64.exe"
$hifiSetup = Join-Path $InstallDir "v8\hifiv8\HiFiCableAsioBridgeSetup.exe"

# Pre-trust Vincent Burel driver signing certs so silent install never prompts
foreach ($exePath in @($vbcSetup, $hifiSetup)) {
    if (Test-Path $exePath) {
        $sig = Get-AuthenticodeSignature $exePath
        if ($sig.SignerCertificate) {
            $tmpCer = "$env:TEMP\vb_cert_$(Get-Random).cer"
            [System.IO.File]::WriteAllBytes($tmpCer, $sig.SignerCertificate.Export([System.Security.Cryptography.X509Certificates.X509ContentType]::Cert))
            certutil -addstore TrustedPublisher $tmpCer | Out-Null
            Remove-Item $tmpCer -Force -EA 0
        }
    }
}

if ($sndNames -notlike "*VB-Audio Virtual Cable*" -and (Test-Path $vbcSetup)) {
    Write-Host "Installing VB-Audio Virtual Cable..."
    $p1 = Start-Process $vbcSetup -ArgumentList "-i","-h" -PassThru
    if (-not $p1.WaitForExit(35000)) { $p1 | Stop-Process -Force -EA 0 }
    $needReboot = $true
}
if ($sndNames -notlike "*VB-Audio Hi-Fi Cable*" -and (Test-Path $hifiSetup)) {
    Write-Host "Installing VB-Audio Hi-Fi Cable..."
    $p2 = Start-Process $hifiSetup -ArgumentList "/S" -PassThru
    if (-not $p2.WaitForExit(35000)) { $p2 | Stop-Process -Force -EA 0 }
    Start-Sleep -Seconds 3
    $needReboot = $true
}
Restart-Service Audiosrv -Force
Start-Sleep -Seconds 2

Write-Host "=== [5/6] Standardizing Audio Formats (48kHz/24b), Defaults & Volumes ==="
# Copy 48000Hz/24-bit device format from CABLE Output -> all VB-Audio Render & Capture endpoints via IPolicyConfig::SetDeviceFormat
$src48Id = $null
Get-ChildItem "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Capture" -EA 0 | ForEach-Object {
    $k = Get-ItemProperty $_.PSPath -EA 0
    if ($k.DeviceState -eq 1) {
        $p = Get-ItemProperty "$($_.PSPath)\Properties" -EA 0
        if ($p.'{b3f8fa53-0004-438e-9003-51a46e139bfc},6' -eq 'VB-Audio Virtual Cable') {
            $src48Id = "{0.0.1.00000000}.$($_.PSChildName)"
        }
    }
}
if ($src48Id) {
    @(@('Render','0'), @('Capture','1')) | ForEach-Object {
        $fl = $_[0]; $pfx = $_[1]
        Get-ChildItem "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\$fl" -EA 0 | ForEach-Object {
            $k = Get-ItemProperty $_.PSPath -EA 0
            if ($k.DeviceState -eq 1) {
                $p = Get-ItemProperty "$($_.PSPath)\Properties" -EA 0
                if ($p.'{b3f8fa53-0004-438e-9003-51a46e139bfc},6' -like '*VB-Audio*') {
                    $dstId = "{0.0.$pfx.00000000}.$($_.PSChildName)"
                    [RdpAudioUtil]::CopyDeviceFormat($src48Id, $dstId) | Out-Null
                }
            }
        }
    }
}
Start-Sleep -Seconds 1

# Set Default Playback = VB-Audio Virtual Cable (CABLE Input / Speakers), Default Recording = Hi-Fi Cable Output
Get-ChildItem "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render" -EA 0 | ForEach-Object {
    $k = Get-ItemProperty $_.PSPath -EA 0
    if ($k.DeviceState -eq 1) {
        $p = Get-ItemProperty "$($_.PSPath)\Properties" -EA 0
        $nm = "$($p.'{a45c254e-df1c-4efd-8020-67d146a850e0},2') ($($p.'{b3f8fa53-0004-438e-9003-51a46e139bfc},6'))"
        if ($nm -like '*VB-Audio Virtual Cable*' -and $nm -notlike '*16*') {
            [RdpAudioUtil]::SetDefaultAllRoles("{0.0.0.00000000}.$($_.PSChildName)") | Out-Null
            [RdpAudioUtil]::SetVolUnmute($_.PSChildName, 0.80)
        } elseif ($nm -like '*VB-Audio Hi-Fi*' -and $nm -notlike '*16*') {
            [RdpAudioUtil]::SetVolUnmute($_.PSChildName, 1.00)
        }
    }
}
Get-ChildItem "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Capture" -EA 0 | ForEach-Object {
    $k = Get-ItemProperty $_.PSPath -EA 0
    if ($k.DeviceState -eq 1) {
        $p = Get-ItemProperty "$($_.PSPath)\Properties" -EA 0
        $nm = "$($p.'{a45c254e-df1c-4efd-8020-67d146a850e0},2') ($($p.'{b3f8fa53-0004-438e-9003-51a46e139bfc},6'))"
        if ($nm -like '*Hi-Fi Cable Output*') {
            [RdpAudioUtil]::SetDefaultAllRoles("{0.0.1.00000000}.$($_.PSChildName)") | Out-Null
            [RdpAudioUtil]::SetVolUnmute($_.PSChildName, 0.85)
        } elseif ($nm -like '*CABLE Output*') {
            [RdpAudioUtil]::SetVolUnmute($_.PSChildName, 0.90)
        }
    }
}

Write-Host "=== [6/6] Configuring Edge Policies, Mic Ranking & Desktop Shortcuts ==="
New-Item -Path "HKLM:\SOFTWARE\Policies\Microsoft\Edge" -Force | Out-Null
Set-ItemProperty "HKLM:\SOFTWARE\Policies\Microsoft\Edge" -Name "EfficiencyModeEnabled" -Type DWord -Value 0
Set-ItemProperty "HKLM:\SOFTWARE\Policies\Microsoft\Edge" -Name "SleepingTabsEnabled" -Type DWord -Value 0
Set-ItemProperty "HKLM:\SOFTWARE\Policies\Microsoft\Edge" -Name "IntensiveWakeUpThrottlingEnabled" -Type DWord -Value 0
Set-ItemProperty "HKLM:\SOFTWARE\Policies\Microsoft\Edge" -Name "BackgroundModeEnabled" -Type DWord -Value 0
Set-ItemProperty "HKLM:\SOFTWARE\Policies\Microsoft\Edge" -Name "AudioCaptureAllowed" -Type DWord -Value 1
$allowUrls = "HKLM:\SOFTWARE\Policies\Microsoft\Edge\AudioCaptureAllowedUrls"
New-Item -Path $allowUrls -Force | Out-Null
Set-ItemProperty $allowUrls -Name "1" -Value "https://clientv85.tbsdialer.com"
Set-ItemProperty $allowUrls -Name "2" -Value "https://web.whatsapp.com"

# Update Edge Default\Preferences mic allow + Hi-Fi Cable Output #1 ranking (requires Edge closed briefly)
Stop-Process -Name msedge -Force -EA 0
Start-Sleep -Milliseconds 600
$edgeUserDir = "$env:LOCALAPPDATA\Microsoft\Edge\User Data\Default"
if (-not (Test-Path $edgeUserDir)) { New-Item -ItemType Directory -Path $edgeUserDir -Force | Out-Null }
$prefPath = Join-Path $edgeUserDir "Preferences"
if (Test-Path $prefPath) {
    $prefJson = Get-Content $prefPath -Raw | ConvertFrom-Json
} else {
    $prefJson = [PSCustomObject]@{}
}
if (-not $prefJson.media) { $prefJson | Add-Member -NotePropertyName "media" -NotePropertyValue ([PSCustomObject]@{}) -Force }
$prefJson.media | Add-Member -NotePropertyName "audio_input" -NotePropertyValue ([PSCustomObject]@{
    user_preference_ranking = @("Hi-Fi Cable Output (VB-Audio Hi-Fi Cable)", "CABLE Output (VB-Audio Virtual Cable)")
}) -Force
if (-not $prefJson.profile) { $prefJson | Add-Member -NotePropertyName "profile" -NotePropertyValue ([PSCustomObject]@{}) -Force }
if (-not $prefJson.profile.content_settings) { $prefJson.profile | Add-Member -NotePropertyName "content_settings" -NotePropertyValue ([PSCustomObject]@{}) -Force }
if (-not $prefJson.profile.content_settings.exceptions) { $prefJson.profile.content_settings | Add-Member -NotePropertyName "exceptions" -NotePropertyValue ([PSCustomObject]@{}) -Force }
if (-not $prefJson.profile.content_settings.exceptions.media_stream_mic) {
    $prefJson.profile.content_settings.exceptions | Add-Member -NotePropertyName "media_stream_mic" -NotePropertyValue ([PSCustomObject]@{}) -Force
}
$allowRule = [PSCustomObject]@{ last_modified = "13442520642050085"; setting = 1 }
$prefJson.profile.content_settings.exceptions.media_stream_mic | Add-Member -NotePropertyName "https://clientv85.tbsdialer.com:443,*" -NotePropertyValue $allowRule -Force
$prefJson.profile.content_settings.exceptions.media_stream_mic | Add-Member -NotePropertyName "https://web.whatsapp.com:443,*" -NotePropertyValue $allowRule -Force
[System.IO.File]::WriteAllText($prefPath, ($prefJson | ConvertTo-Json -Depth 12 -Compress), $utf8NoBom)

# Create clean Desktop Shortcuts (High-priority SarahAgent + Edge auto-loading C:\SarahAgent\chrome_extension)
$wsh = New-Object -ComObject WScript.Shell
$desk = [Environment]::GetFolderPath("Desktop")

$s1 = $wsh.CreateShortcut((Join-Path $desk "SarahAgent.lnk"))
$s1.TargetPath = "$env:SystemRoot\System32\cmd.exe"
$s1.Arguments = "/c start `"`" /high `"$InstallDir\SarahAgent.exe`""
$s1.WorkingDirectory = $InstallDir
$s1.IconLocation = "$InstallDir\SarahAgent.exe,0"
$s1.WindowStyle = 7
$s1.Save()

$edgeExe = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if (-not (Test-Path $edgeExe)) { $edgeExe = "C:\Program Files\Microsoft\Edge\Application\msedge.exe" }
if (Test-Path $edgeExe) {
    $profDir = Join-Path $InstallDir "edge_profile"
    $profDef = Join-Path $profDir "Default"
    New-Item -ItemType Directory -Path $profDef -Force | Out-Null
    Copy-Item $prefPath (Join-Path $profDef "Preferences") -Force -EA 0

    # Enable Developer mode on isolated Edge profile via CDP so --load-extension never triggers DISABLE_UNSUPPORTED_DEVELOPER_EXTENSION (16777216)
    try {
        $taskPrn = New-ScheduledTaskPrincipal -UserId "Administrator" -LogonType Interactive
        $ct = [System.Threading.CancellationToken]::None
        $cdpCmd = "@echo off`r`nstart `"`" `"$edgeExe`" --user-data-dir=`"$profDir`" --remote-debugging-port=9222 --no-first-run --no-default-browser-check `"about:blank`"`r`n"
        [System.IO.File]::WriteAllText("C:\edge_cdp_init.cmd", $cdpCmd, [System.Text.Encoding]::ASCII)
        Register-ScheduledTask -TaskName "EdgeCdpInit" -Action (New-ScheduledTaskAction -Execute "C:\edge_cdp_init.cmd") -Principal $taskPrn -Force | Out-Null
        Start-ScheduledTask -TaskName "EdgeCdpInit"
        $wsUrl = $null
        for ($i = 0; $i -lt 15; $i++) {
            Start-Sleep -Seconds 1
            try {
                $pages = Invoke-RestMethod "http://127.0.0.1:9222/json" -TimeoutSec 2
                $p = $pages | Where-Object { $_.type -eq "page" } | Select-Object -First 1
                if ($p) { $wsUrl = $p.webSocketDebuggerUrl; break }
            } catch {}
        }
        Unregister-ScheduledTask -TaskName "EdgeCdpInit" -Confirm:$false -EA 0
        Remove-Item "C:\edge_cdp_init.cmd" -Force -EA 0
        if ($wsUrl) {
            $ws = New-Object System.Net.WebSockets.ClientWebSocket
            $ws.ConnectAsync([Uri]$wsUrl, $ct).Wait()
            $sendCdp = {
                param($cid, $meth, $pObj)
                $js = @{ id = $cid; method = $meth; params = $pObj } | ConvertTo-Json -Depth 6 -Compress
                $by = [System.Text.Encoding]::UTF8.GetBytes($js)
                $ws.SendAsync((New-Object System.ArraySegment[byte] -ArgumentList @(,$by)), [System.Net.WebSockets.WebSocketMessageType]::Text, $true, $ct).Wait()
                $rb = New-Object byte[] 32768
                for ($k = 0; $k -lt 20; $k++) {
                    $rs = $ws.ReceiveAsync((New-Object System.ArraySegment[byte] -ArgumentList @(,$rb)), $ct).Result
                    $tx = [System.Text.Encoding]::UTF8.GetString($rb, 0, $rs.Count)
                    if ($tx -match "`"id`":$cid\b") { return $tx }
                }
                return ""
            }
            & $sendCdp 1 "Page.navigate" @{ url = "edge://extensions" } | Out-Null
            Start-Sleep -Seconds 3
            & $sendCdp 2 "Runtime.evaluate" @{ expression = "new Promise((res)=>{ chrome.developerPrivate.updateProfileConfiguration({inDeveloperMode:true}, ()=>setTimeout(()=>res('OK'), 1200)); })"; awaitPromise = $true; returnByValue = $true } | Out-Null
            & $sendCdp 3 "Browser.close" @{} | Out-Null
            try { $ws.CloseAsync([System.Net.WebSockets.WebSocketCloseStatus]::NormalClosure, "done", $ct).Wait() } catch {}
            for ($j = 0; $j -lt 10; $j++) { if (-not (Get-Process msedge -EA 0)) { break }; Start-Sleep -Milliseconds 500 }
        }
        Stop-Process -Name msedge -Force -EA 0
    } catch {
        Write-Warning "Edge CDP Developer mode setup skipped: $($_.Exception.Message)"
        Stop-Process -Name msedge -Force -EA 0
    }

    $s2 = $wsh.CreateShortcut((Join-Path $desk "VICIdial Edge (Sarah).lnk"))
    $s2.TargetPath = $edgeExe
    $s2.Arguments = "--user-data-dir=`"$profDir`" --load-extension=`"$InstallDir\chrome_extension`" --no-first-run --no-default-browser-check `"$DialerUrl`""
    $s2.WorkingDirectory = Split-Path $edgeExe
    $s2.Save()
}

Show-Audit
if ($needReboot) { "REBOOT_REQUIRED=True" } else { "REBOOT_REQUIRED=False" }
