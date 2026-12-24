param([Parameter(Mandatory)][ValidateSet('observe','launcher','capture','pipeline','meshcheck','collect','replay','live','restore')][string]$Mode)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$game='C:\Program Files (x86)\Steam\steamapps\common\DOOMTheDarkAges'
function Get-LocalDigest([string]$file){(Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash}
if(Get-Process -Name DOOMTheDarkAges,idTechLauncher -ErrorAction SilentlyContinue){throw 'Exit the game and launcher first'}
$previous="$root\originals\vulkan-1.dll"
$target="$game\vulkan-1.dll"
if((Get-LocalDigest $previous) -ne '49AD63B2E069D7E2DACC656F1ECBD4992ABBF8D2AF9E70ECABB887A859FFF911'){throw 'Backup does not match the original Thanos DLL'}
$known=@((Get-LocalDigest $previous))
foreach($m in 'observe','launcher','capture','pipeline','meshcheck','collect','replay','live'){
    $path="$root\build\$m\vulkan-1.dll"
    if(Test-Path -LiteralPath $path){$known+=Get-LocalDigest $path}
}
if((Get-LocalDigest $target) -notin $known){throw 'Unexpected DLL in game folder, refusing overwrite'}
$source=$previous
if($Mode -ne 'restore'){
    if((Get-LocalDigest "$game\idTechLauncher.exe") -ne '6C71B3D6D010D5A8035BDA88E002105AB8C00EEA20589F338B12511FCCAF71CC' -or
       (Get-LocalDigest "$game\DOOMTheDarkAges.exe") -ne '80AE52B96B0060122A8B4EA402490B838E5B791C5D5D2F161D970556E3D86D6F'){throw 'Different game build'}
    if((Get-LocalDigest "$game\vulkan-1_real.dll") -ne (Get-LocalDigest "$env:windir\System32\vulkan-1.dll")){throw 'Loader mismatch'}
    $source="$root\build\$Mode\vulkan-1.dll"
}
$expected=Get-LocalDigest $source
Copy-Item -LiteralPath $source -Destination $target -Force
if((Get-LocalDigest $target) -ne $expected){throw 'Verification failed'}
Write-Output "$Mode $expected"
