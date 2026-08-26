$ErrorActionPreference = 'Stop'
$ws = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('Desktop')
$lnkPath = Join-Path $desktop 'gg-tetris.lnk'
$lnk = $ws.CreateShortcut($lnkPath)
$py = (Get-Command python).Source
$lnk.TargetPath = $env:ComSpec
$lnk.Arguments = '/k cd /d "C:\GitHub Projects\_active\gg-tetris" && title gg-tetris && python tetris.py'
$lnk.WorkingDirectory = 'C:\GitHub Projects\_active\gg-tetris'
$lnk.IconLocation = "$py,0"
$lnk.Description = 'gg-tetris - Terminal Tetris by Gian'
$lnk.Save()
Write-Output "CREATED $lnkPath"
Write-Output "PY=$py"
