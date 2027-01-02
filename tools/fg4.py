"""Freeze Lab 4. Only public, aggregate counters leave the game process."""
import struct
from gameprocess import processes

LOADER='amd_fidelityfx_loader_vk.dll'
ORIGINAL='dp_fsr4_original.dll'
PROVIDER='amd_fidelityfx_framegeneration_vk.dll'
KNOWN_LOADER='a7731869c2d2d4a660f76a8554827f307ed90cd2ba408a888d0891400033813c'
KNOWN_PROVIDER='ba1aade1b736a28734751e5bfe81a4b40019112c6ad390cf83ed7a199f237b78'
FIELDS=('config_calls','requested_on','native_pauses','held','resumes','changes','errors','phase',
        'valid_samples','manual_hold','foreground','bypassed','last_tick','forwarded','returned',
        'swapchain_creates','toggles')
DATA=struct.Struct('<'+'Q'*len(FIELDS))
MAGIC=0x46534c34
PHASES=('unseen','game_paused','manual_hold','background','stabilizing','enabled')
def external():
    try:return 'losslessscaling.exe' in processes()
    except OSError:return None

def sample(view,offset,now):
    if len(view)<offset+8+DATA.size:return {}
    data=dict(zip(FIELDS,DATA.unpack_from(view,offset+8)))
    phase=data['phase']
    data['phase']=PHASES[phase] if phase<len(PHASES) else 'unknown'
    t=data.pop('last_tick')
    data['age_ms']=max(0,now-t) if t else None
    data['guard_requested']=struct.unpack_from('<Q',view,offset)[0]==MAGIC
    return data
