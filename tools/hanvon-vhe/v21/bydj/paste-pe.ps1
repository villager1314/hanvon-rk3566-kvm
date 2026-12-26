param([string]$Text=(Get-Clipboard -Raw),[switch]$Enter)
$ErrorActionPreference='Stop'
if ($Enter) {throw 'Automatic Enter disabled. Review the text and press Enter in PE yourself.'}
if (!$Text -or $Text -match '[^\x20-\x7e]' -or $Text.Length -gt 1024) {throw 'Use one line of printable ASCII (up to 1024 characters).'}
if (!$env:ANDROID_SERIAL -or !(& adb forward --list | Where-Object {$_ -match "^$([regex]::Escape($env:ANDROID_SERIAL))\s+tcp:5901\s+tcp:5901\s*$"})) {throw 'PE VNC forward missing'}
$Text | python -B "$PSScriptRoot\paste_pe.py"
if ($LASTEXITCODE) {throw 'VNC input failed'}
