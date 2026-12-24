$ErrorActionPreference='Stop'
foreach ($mode in 'observe','launcher','capture','pipeline'){
    Copy-Item build\probe.exe "build\$mode\probe.exe" -Force
    Copy-Item build\probe.exe "build\$mode\idTechLauncher.exe" -Force
    & ".\build\$mode\probe.exe" 0
    if($LASTEXITCODE){throw "$mode probe $LASTEXITCODE"}
    & ".\build\$mode\idTechLauncher.exe" ([int]($mode -ne 'observe'))
    if($LASTEXITCODE){throw "$mode launcher $LASTEXITCODE"}
}
Copy-Item build\probe.exe build\capture\DOOMTheDarkAges.exe -Force
& .\build\capture\DOOMTheDarkAges.exe 0 fp16
if($LASTEXITCODE){throw 'capture simulation failed'}
Copy-Item build\probe.exe build\pipeline\DOOMTheDarkAges.exe -Force
& .\build\pipeline\DOOMTheDarkAges.exe 1 pipeline
if($LASTEXITCODE){throw 'pipeline simulation failed'}
Copy-Item build\probe.exe build\meshcheck\DOOMTheDarkAges.exe -Force
& .\build\meshcheck\DOOMTheDarkAges.exe 1 meshcheck
if($LASTEXITCODE){throw 'mesh gate simulation failed'}
& .\build\guard\DOOMTheDarkAges.exe
if($LASTEXITCODE){throw 'null-stage guard failed'}
& .\build\collect\DOOMTheDarkAges.exe '+r_allowRayTracingOnOlderGPUs' '1'
if($LASTEXITCODE -ne 73){throw 'collector did not stop at the expected checkpoint'}
Write-Output 'PASS isolated collector exit 73'
