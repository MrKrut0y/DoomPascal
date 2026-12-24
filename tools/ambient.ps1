$ErrorActionPreference='Stop'
python src\ambient.py
if($LASTEXITCODE){throw 'SPIR-V generation failed'}
& .\build\spvtools\spirv-val.exe --target-env vulkan1.2 build\ambient.spv
if($LASTEXITCODE){throw 'Validation failed'}
if((Get-FileHash build\guard\vulkan-1_real.dll).Hash -ne (Get-FileHash "$env:windir\System32\vulkan-1.dll").Hash){throw 'Loader mismatch'}
g++ -std=c++17 -O2 -Wall -Wextra -Wno-missing-field-initializers -static -I build\Vulkan-Headers-1.4.312\include tests\ambient.cpp build\libreal.a -o build\guard\ambient.exe
if($LASTEXITCODE){throw 'Compilation failed'}
& .\build\guard\ambient.exe | Tee-Object evidence\ambient.txt
if($LASTEXITCODE){throw 'Compute verification failed'}
