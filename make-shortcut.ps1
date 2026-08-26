param(
    [string]$ShortcutPath = (Join-Path ([Environment]::GetFolderPath('Desktop')) 'gg-tetris.lnk')
)

$ErrorActionPreference = 'Stop'
$projectDir = $PSScriptRoot
$gameScript = Join-Path $projectDir 'tetris.py'

if (-not (Test-Path -LiteralPath $gameScript -PathType Leaf)) {
    throw "tetris.py not found beside make-shortcut.ps1: $gameScript"
}

$ws = New-Object -ComObject WScript.Shell
$lnkPath = [IO.Path]::GetFullPath($ShortcutPath)
$lnk = $ws.CreateShortcut($lnkPath)
$pythonCommand = Get-Command py.exe -ErrorAction SilentlyContinue
if ($null -ne $pythonCommand) {
    $py = $pythonCommand.Source
    $pythonArgs = '-3 '
} else {
    $py = (Get-Command python.exe -ErrorAction Stop).Source
    $pythonArgs = ''
}
$launchCommand = "`"$py`" $pythonArgs`"$gameScript`""
$lnk.TargetPath = $env:ComSpec
$lnk.Arguments = "/k `"$launchCommand`""
$lnk.WorkingDirectory = $projectDir
$lnk.IconLocation = "$py,0"
$lnk.Description = 'gg-tetris - Terminal Tetris by Gian'
$lnk.Save()
Write-Output "CREATED $lnkPath"
Write-Output "PY=$py"
