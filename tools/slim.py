"""Rewrite the few modules that take AMD's Polaris driver minutes to load.

They need no lowering: spirv-opt's standard passes are enough, and why that
avoids the stall is not understood.
"""
import hashlib
import loopcap
import promote

# Proxy log ids of the stalling modules (also listed in src/proxy.cpp).
STALL={'e7258da0','a4065db9'}

def selected(raw):
    return loopcap.log_id(raw) in STALL

def analyze(file,target):
    row={'hash':file.stem.split('-')[-1],'sha256':hashlib.sha256(file.read_bytes()).hexdigest()}
    try:
        output=target/file.name
        promote.validate(file)
        promote.call('opt','-O','--target-env=vulkan1.3','--scalar-block-layout',file,'-o',output)
        promote.validate(output)
        row['converted_sha256']=hashlib.sha256(output.read_bytes()).hexdigest()
        row.update(validation='PASS',slimmed=True)
    except Exception as e:
        # The proxy then loads the original, so this is no failed conversion.
        row.update(validation='STOP',optional=True)
        row['reason']=(getattr(e,'stderr',None) or str(e) or type(e).__name__)[:240]
        print('Slimming failed, shader left as it is: '+row['reason'],flush=True)
    return row
