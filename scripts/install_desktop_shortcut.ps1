$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$desktop = [Environment]::GetFolderPath('Desktop')
$shortcut = Join-Path $desktop 'Irodori-TTS Bridge.lnk'
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($shortcut)
$link.TargetPath = Join-Path $repo 'run_bridge.bat'
$link.WorkingDirectory = $repo
$link.WindowStyle = 7
$link.Description = 'Irodori-TTS Bridge launcher'
$link.Save()
Write-Host "created: $shortcut"