# Run only after starting tools/translate.py for live. Restore the previous state on exit.
param([ValidateSet('collect','replay','live')][string]$Mode='live')
$ErrorActionPreference='Stop'
$project=Split-Path -Parent $PSScriptRoot
Push-Location $project
try{
    if(Get-Process -Name DOOMTheDarkAges,idTechLauncher,BsSndRpt64 -ErrorAction SilentlyContinue){throw 'A game, launcher or crash dialog is still open'}
    $since=Get-Date
    & "$PSScriptRoot\mode.ps1" $Mode
    try{
        & "$PSScriptRoot\dialogs.ps1" test
        try{
            Start-Process -FilePath 'C:\Program Files (x86)\Steam\Steam.exe' -ArgumentList '-applaunch','3017860','+r_allowRayTracingOnOlderGPUs','1','+r_rayTraceOpaqueUseRayQueries','0','+r_irradianceVolume','0','+r_raytracedReflections','0' -WindowStyle Hidden
            python tools\monitor.py 150 | Tee-Object -FilePath evidence\process.txt -Append
        }finally{
            while(Get-Process DOOMTheDarkAges,idTechLauncher -ErrorAction SilentlyContinue){Start-Sleep -Seconds 2}
            & "$PSScriptRoot\dialogs.ps1" restore
        }
    }finally{
        & "$PSScriptRoot\mode.ps1" restore
        Get-ChildItem -LiteralPath $env:TEMP -Filter 'doom-vk-*.log' | Where-Object LastWriteTime -ge $since | Copy-Item -Destination logs
    }
    python tools\metrics.py | Select-Object -Last 1
}finally{Pop-Location}
