param([string]$AppDir = $PSScriptRoot)
$ErrorActionPreference = 'Stop'
$AppDir = (Resolve-Path -LiteralPath $AppDir).Path
$python = Join-Path $AppDir '.venv\Scripts\pythonw.exe'
$app = Join-Path $AppDir 'wildsift.py'
$ico = Join-Path $AppDir 'wildsift_v032.ico'
foreach ($f in @($python,$app,$ico)) { if (!(Test-Path -LiteralPath $f -PathType Leaf)) { throw "Missing file: $f" } }
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path $desktop 'WildSift.lnk'))
$link.TargetPath = $python
$link.Arguments = '"' + $app + '"'
$link.WorkingDirectory = $AppDir
$link.IconLocation = $ico + ',0'
$link.Description = 'WildSift - Field Edition - Muzi'
$link.Save()
Write-Host 'WildSift shortcut created.'
