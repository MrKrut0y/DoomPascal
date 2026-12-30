"""Decode bounded, session-local pre-present telemetry. No pointers or file paths."""
import re
import struct
from lab6_apis import APIS

THREADS,DEPTH,QUERIES=128,64,2048
HEADER=struct.Struct('<8Q')
COUNTS=struct.Struct('<128Q')
EVENT=struct.Struct('<QQQQqQ')
LANE=16+DEPTH*EVENT.size
QUERY=struct.Struct('<5Q120s')
ROWS=HEADER.size+COUNTS.size
TABLE=ROWS+THREADS*LANE
SIZE=TABLE+QUERIES*QUERY.size
MILESTONES=('vkCreateSwapchainKHR','vkGetSwapchainImagesKHR','vkDeviceWaitIdle',
            'vkQueueSubmit','vkQueueSubmit2','vkAcquireNextImageKHR','vkAcquireNextImage2KHR',
            'vkQueuePresentKHR')

def decode(view,offset,start,freq):
    def us(t):
        if start and freq and t>=start:return (t-start)*1000000//freq
    # Read publication markers before and after for snapshots of a running game.
    stamp,tid,total,dropped,rejected,_,stop,_=HEADER.unpack_from(view,offset)
    cutoff=stamp-1 if stamp else None
    counts=COUNTS.unpack_from(view,offset+HEADER.size)
    result=dict(frozen=bool(stamp),cutoff=cutoff,thread=tid or None,at_us=us(stop),
                lost_thread_calls=dropped,depth_per_thread=DEPTH,
                counts={name:n for name,n in zip(APIS,counts) if n},
                milestones={name:counts[APIS.index(name)] for name in MILESTONES})
    events=[]
    for i in range(THREADS):
        row=offset+ROWS+i*LANE
        thread,number=struct.unpack_from('<QQ',view,row)
        if not thread:continue
        for j in range(min(DEPTH,number)):
            pos=row+16+j*EVENT.size
            seq,api,begin,end,code,_=EVENT.unpack_from(view,pos)
            if not seq or api>=len(APIS) or (stamp and (seq>cutoff or begin>stop)):continue
            if struct.unpack_from('<Q',view,pos)[0]!=seq:continue
            event=dict(id=seq,thread=thread,api=APIS[api],begin_us=us(begin))
            if end and (not stamp or end<=stop):
                event.update(end_us=us(end),result=code)
            events.append(event)
    events.sort(key=lambda e:e['id'])
    result['recent']=events[-64:]
    result['on_fault_thread']=[e for e in events if e['thread']==tid]
    result['open_calls']=[e for e in events if 'result' not in e][-32:]
    unavailable={}
    for i in range(min(QUERIES,total)):
        pos=offset+TABLE+QUERY.size*i
        index,thread,t,after,flags,raw=QUERY.unpack_from(view,pos)
        if index!=i+1 or (stamp and t>stop):continue
        raw=raw.split(b'\0',1)[0]
        if not re.fullmatch(rb'vk[A-Za-z0-9_]{1,117}',raw):continue
        key=(raw.decode('ascii'),flags)
        if key not in unavailable:
            unavailable[key]=dict(api=key[0],scope='device' if flags&1 else 'instance',
                loader_available=bool(flags&2),game_available=bool(flags&4),
                count=0,first_us=us(t),on_fault_thread=False)
        item=unavailable[key]
        item['count']+=1
        item['on_fault_thread'] |= thread==tid
        item.update(last_thread=thread,last_us=us(t),last_after_id=after)
    result['lookups']=dict(entries=list(unavailable.values()),overflow=max(0,total-QUERIES),
                           rejected_names=rejected)
    return result
