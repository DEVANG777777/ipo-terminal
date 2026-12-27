$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$DesktopDir = [Environment]::GetFolderPath("Desktop")
$ShortcutPath = Join-Path $DesktopDir "IPO Terminal.lnk"
$AppScript = Join-Path $ProjectRoot "desktop_app.py"
$IconFile = Join-Path $ProjectRoot "ipo_terminal.ico"

$Pyw = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
if (-not $Pyw) {
    $Candidate = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\pythonw.exe"
    if (Test-Path $Candidate) { $Pyw = $Candidate }
}
if (-not $Pyw) {
    throw "pythonw.exe not found. Please install Python 3.10+."
}

$TmpShortcut = Join-Path $env:TEMP "IPO Terminal.lnk"
$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($TmpShortcut)
$Shortcut.TargetPath = $Pyw
$Shortcut.Arguments = "`"$AppScript`""
$Shortcut.WorkingDirectory = $ProjectRoot
$Shortcut.Description = "IPO Research Terminal (Blue / White / Black Desktop App)"
if (Test-Path $IconFile) {
    $Shortcut.IconLocation = "$IconFile,0"
}
$Shortcut.WindowStyle = 1
$Shortcut.Save()
Move-Item -LiteralPath $TmpShortcut -Destination $ShortcutPath -Force
if (-not (Test-Path -LiteralPath $ShortcutPath)) {
    throw "Failed to place shortcut at $ShortcutPath"
}
Write-Host "Shortcut created successfully: $ShortcutPath"
