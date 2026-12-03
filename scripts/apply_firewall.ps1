$rule = 'Irodori TTS Bridge (Tailnet)'
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Start-Process powershell -Verb RunAs -ArgumentList @(
        '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`""
    )
    exit
}

& netsh advfirewall firewall delete rule "name=$rule" | Out-Null
& netsh advfirewall firewall add rule "name=$rule" dir=in action=allow protocol=TCP localport=8765 remoteip=100.64.0.0/10 profile=any
& netsh advfirewall firewall show rule "name=$rule"