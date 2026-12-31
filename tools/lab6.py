"""Decode bounded, session-local pre-present telemetry. No pointers or file paths."""
import re
import struct
from lab6_apis import APIS
from idle_apis import EXTRA
APIS=APIS+EXTRA

THREADS,DEPTH,QUERIES=128,64,8192
HEADER=struct.Struct('<8Q')
COUNTS=struct.Struct('<256Q')
EVENT=struct.Struct('<QQQQqQ')
IDLES,AFTER=8,32
WINDOW=48+AFTER*EVENT.size
LANE=24+DEPTH*EVENT.size+IDLES*WINDOW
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
    windows=[]
    def read_window(pos,thread):
        seq,begin,end,code,index,count=struct.unpack_from('<QQQqQQ',view,pos)
        if not seq or (stamp and (seq>cutoff or end>stop)):return
        calls=[]
        for n in range(min(count,AFTER)):
            idx=pos+48+n*EVENT.size
            key,api,t0,t1,status,_=EVENT.unpack_from(view,idx)
            if key<=seq or api>=len(APIS) or t0<end or (stamp and (key>cutoff or t0>stop)):continue
            if struct.unpack_from('<Q',view,idx)[0]!=key:continue
            event=dict(api=APIS[api],id=key,after_us=(t0-end)*1000000//freq if freq else None)
            if t1 and (not stamp or t1<=stop):event['result']=status
            calls.append(event)
        if struct.unpack_from('<Q',view,pos)[0]!=seq:return
        windows.append(dict(thread=thread,on_fault_thread=thread==tid,ordinal=index,id=seq,
                            begin_us=us(begin),end_us=us(end),result=code,following=calls))
    for i in range(THREADS):
        row=offset+ROWS+i*LANE
        thread,number,waits=struct.unpack_from('<QQQ',view,row)
        if not thread:continue
        for j in range(min(IDLES,waits)):
            read_window(row+24+DEPTH*EVENT.size+j*WINDOW,thread)
        for j in range(min(DEPTH,number)):
            pos=row+24+j*EVENT.size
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
    windows.sort(key=lambda w:w['id'])
    result['device_idle_windows']=windows
    same=[w for w in windows if w['on_fault_thread']]
    if same and stamp:
        anchor=same[-1]
        result['fault_after_idle']=dict(wait_id=anchor['id'],ordinal=anchor['ordinal'],
            gap_us=us(stop)-anchor['end_us'] if anchor['end_us'] is not None and us(stop) is not None else None,
            next_call=anchor['following'][0]['api'] if anchor['following'] else None,
            wait_result=anchor['result'])
    result['tracked_apis']=len(APIS)
    available={'device':set(),'instance':set()}
    unavailable={}
    sizes='vkGetAccelerationStructureBuildSizesKHR'
    size_queries=dict(device_lookups=0,device_resolved=0,calls=result['counts'].get(sizes,0))
    for i in range(min(QUERIES,total)):
        pos=offset+TABLE+QUERY.size*i
        index,thread,t,after,flags,raw=QUERY.unpack_from(view,pos)
        if index!=i+1 or (stamp and t>stop):continue
        raw=raw.split(b'\0',1)[0]
        if not re.fullmatch(rb'vk[A-Za-z0-9_]{1,117}',raw):continue
        if flags&1 and raw==sizes.encode('ascii'):
            size_queries['device_lookups']+=1
            size_queries['device_resolved']+=int(bool(flags&4))
        if (flags&6)==6:
            available['device' if flags&1 else 'instance'].add(raw.decode('ascii'))
            continue
        key=(raw.decode('ascii'),flags)
        if key not in unavailable:
            unavailable[key]=dict(api=key[0],scope='device' if flags&1 else 'instance',
                loader_available=bool(flags&2),game_available=bool(flags&4),
                count=0,first_us=us(t),on_fault_thread=False)
        item=unavailable[key]
        item['count']+=1
        item['on_fault_thread'] |= thread==tid
        item.update(last_thread=thread,last_us=us(t),last_after_id=after)
    result['as_build_sizes']=size_queries
    result['lookups']=dict(available={k:sorted(v) for k,v in available.items()},entries=list(unavailable.values()),overflow=max(0,total-QUERIES),
                           rejected_names=rejected)
    return result
