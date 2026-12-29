import subprocess, struct

def generate(b,spv):
    subprocess.run([spv/'spirv-as.exe','--target-env','vulkan1.3','src/discard.spvasm','-o',b/'discard.spv'],check=True)
    subprocess.run([spv/'spirv-val.exe','--target-env','vulkan1.3',b/'discard.spv'],check=True)
    (b/'discard.inc').write_text(','.join(hex(w) for w, in struct.iter_unpack('<I',(b/'discard.spv').read_bytes())))
