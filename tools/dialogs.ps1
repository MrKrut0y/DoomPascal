param([Parameter(Mandatory)][ValidateSet('test','restore')][string]$Mode)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$cfg='C:\Program Files (x86)\Steam\steamapps\common\DOOMTheDarkAges\launcherData\base\configs\launcher.cfg'
$old="$root\originals\launcher.cfg"
$tmp="$root\build\launcher-test.cfg"
$origHash='24625EE1EE863AF4E2D60A73D5F8B8123399DBA72FA9A2245513D3AFDD23DABF'
if((Get-FileHash $old).Hash -ne $origHash){throw 'Unexpected backup'}
if(Get-Process idTechLauncher,DOOMTheDarkAges -ErrorAction SilentlyContinue){throw 'Game is running'}
$text=[IO.File]::ReadAllText($old).Replace('rgl_minNvidiaDriverVersion 59636','rgl_minNvidiaDriverVersion 58278')
[IO.File]::WriteAllText($tmp,$text+[Environment]::NewLine+'rgl_showHAGSStartupWarning 0'+[Environment]::NewLine,[Text.Encoding]::ASCII)
if((Get-FileHash $cfg).Hash -notin @($origHash,(Get-FileHash $tmp).Hash)){throw 'Unknown config'}
$from=if($Mode -eq 'restore'){$old}else{$tmp}
Copy-Item -LiteralPath $from -Destination $cfg -Force
if((Get-FileHash $cfg).Hash -ne (Get-FileHash $from).Hash){throw 'Config copy failed'}
Write-Output "$Mode launcher.cfg verified"
