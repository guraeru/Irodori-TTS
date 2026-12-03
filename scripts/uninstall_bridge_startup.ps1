$startup = [Environment]::GetFolderPath('Startup')
$shortcut = Join-Path $startup 'IrodoriTTSBridge.lnk'
if (Test-Path $shortcut) {
    Remove-Item $shortcut -Force
    Write-Host "removed: $shortcut"
} else {
    Write-Host "not installed: $shortcut"
}