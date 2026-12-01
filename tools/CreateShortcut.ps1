# Regenerate the local Windows shortcut after moving this checkout.
$project = Split-Path -Parent $PSScriptRoot
$shell = New-Object -ComObject WScript.Shell
$name = -join (0x62D3,0x5B57,0x6210,0x5E16 | ForEach-Object { [char]$_ })
$link = $shell.CreateShortcut((Join-Path $project "$name.lnk"))
$link.TargetPath = Join-Path $env:SystemRoot 'System32\wscript.exe'
$link.Arguments = '"' + (Join-Path $project 'launch.vbs') + '"'
$link.WorkingDirectory = $project
$link.IconLocation = (Join-Path $project 'copybook\assets\brush.ico') + ',0'
$link.Save()
