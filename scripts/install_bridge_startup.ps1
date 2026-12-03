$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$startup = [Environment]::GetFolderPath('Startup')
$shortcut = Join-Path $startup 'IrodoriTTSBridge.lnk'
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($shortcut)
$link.TargetPath = Join-Path $repo 'scripts\start_bridge.bat'
$link.WorkingDirectory = $repo
$link.WindowStyle = 7
$link.Description = 'Irodori-TTS Tailscale bridge'
$link.Save()
Write-Host "created: $shortcut"