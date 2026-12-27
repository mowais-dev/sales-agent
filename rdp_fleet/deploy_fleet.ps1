param(
    [ValidateSet("full", "update-config", "verify")]
    [string]$Mode = "verify",
    [string]$EnvFile = "$PSScriptRoot\rdp_setup.env",
    [string]$HostsOverride = ""
)

$ErrorActionPreference = "Stop"

# Parse rdp_setup.env
$envMap = @{}
Get-Content $EnvFile | ForEach-Object {
    $line = $_.Trim()
    if (-not $line -or $line.StartsWith("#") -or -not $line.Contains("=")) { return }
    $idx = $line.IndexOf("=")
    $envMap[$line.Substring(0, $idx).Trim()] = $line.Substring($idx + 1).Trim()
}

$sshUser = $envMap["SSH_USER"]
$sshKey = ($envMap["SSH_KEY_PATH"] -replace "^~", $env:USERPROFILE) -replace "/", "\"
$zipLocal = $envMap["LOCAL_SETUP_ZIP"]
$hostsList = if ($HostsOverride) { $HostsOverride -split "," } else { $envMap["RDP_HOSTS"] -split "," }
$hostsList = $hostsList | ForEach-Object { $_.Trim() } | Where-Object { $_ }

$setupScript = Join-Path $PSScriptRoot "setup_rdp.ps1"

Write-Host "============================================================"
Write-Host " SarahAgent RDP Fleet Orchestrator | Mode=$Mode | Hosts=$($hostsList.Count)"
Write-Host "============================================================"

foreach ($ip in $hostsList) {
    Write-Host "`n>>> [$ip] Processing ($Mode)..."
    $target = "$sshUser@$ip"

    if ($Mode -eq "full") {
        if (-not (Test-Path $zipLocal)) { throw "Missing zip: $zipLocal" }
        scp -o StrictHostKeyChecking=no -i $sshKey $zipLocal "${target}:C:/SarahAgent_Setup.zip"
        scp -o StrictHostKeyChecking=no -i $sshKey $setupScript "${target}:C:/setup_rdp.ps1"
        scp -o StrictHostKeyChecking=no -i $sshKey $EnvFile "${target}:C:/rdp_setup.env"
        ssh -o StrictHostKeyChecking=no -i $sshKey $target "powershell -NoProfile -ExecutionPolicy Bypass -File C:\setup_rdp.ps1 -EnvPath C:\rdp_setup.env -ZipPath C:\SarahAgent_Setup.zip"
        ssh -o StrictHostKeyChecking=no -i $sshKey $target "powershell -NoProfile -Command Remove-Item -Force C:\SarahAgent_Setup.zip,C:\setup_rdp.ps1,C:\rdp_setup.env -EA 0"
    }
    elseif ($Mode -eq "update-config") {
        scp -o StrictHostKeyChecking=no -i $sshKey $setupScript "${target}:C:/setup_rdp.ps1"
        scp -o StrictHostKeyChecking=no -i $sshKey $EnvFile "${target}:C:/rdp_setup.env"
        ssh -o StrictHostKeyChecking=no -i $sshKey $target "powershell -NoProfile -ExecutionPolicy Bypass -File C:\setup_rdp.ps1 -EnvPath C:\rdp_setup.env -UpdateConfigOnly"
        ssh -o StrictHostKeyChecking=no -i $sshKey $target "powershell -NoProfile -Command Remove-Item -Force C:\setup_rdp.ps1,C:\rdp_setup.env -EA 0"
    }
    elseif ($Mode -eq "verify") {
        scp -o StrictHostKeyChecking=no -i $sshKey $setupScript "${target}:C:/setup_rdp.ps1"
        scp -o StrictHostKeyChecking=no -i $sshKey $EnvFile "${target}:C:/rdp_setup.env"
        ssh -o StrictHostKeyChecking=no -i $sshKey $target "powershell -NoProfile -ExecutionPolicy Bypass -File C:\setup_rdp.ps1 -EnvPath C:\rdp_setup.env -VerifyOnly"
        ssh -o StrictHostKeyChecking=no -i $sshKey $target "powershell -NoProfile -Command Remove-Item -Force C:\setup_rdp.ps1,C:\rdp_setup.env -EA 0"
    }
}
