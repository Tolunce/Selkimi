param(
    [string]$Pythonw = 'D:\Program Files\Python312\pythonw.exe'
)

# Create a per-user Startup shortcut so Seow's local bridge is available
# after sign-in without a console window. It starts the existing cached
# Seow URL in the background; opening Seow normally later reuses it.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$main = Join-Path $root 'main.pyw'
if (-not (Test-Path -LiteralPath $Pythonw)) { throw "pythonw.exe not found: $Pythonw" }
if (-not (Test-Path -LiteralPath $main)) { throw "main.pyw not found: $main" }
if (-not (Test-Path -LiteralPath (Join-Path $root 'mobile_bridge.py'))) { throw 'Seow mobile bridge is not installed in this checkout.' }
$startup = [Environment]::GetFolderPath('Startup')
$target = Join-Path $startup 'Seow Mobile.lnk'
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($target)
$link.TargetPath = $Pythonw
$link.Arguments = '-X utf8 "' + $main + '" --restore-window'
$link.WorkingDirectory = $root
if (Test-Path -LiteralPath (Join-Path $root 'icon.ico')) { $link.IconLocation = (Join-Path $root 'icon.ico') }
$link.Description = 'Seow background service for the paired phone (local bridge).'
$link.Save()
Write-Output "Installed: $target"
Write-Output "Target: $Pythonw -X utf8 `"$main`" --restore-window"
