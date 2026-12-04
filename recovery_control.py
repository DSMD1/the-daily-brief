"""Pure state transitions shared by automatic/manual V2 preview recovery."""
import argparse,json,time
from pathlib import Path

def plan(state,mode,now):
    cycle=int(state['cycle']);status=state['status']
    auto=int(state.get('automatic_cycles',min(cycle,4)))
    if mode=='automatic':
        return cycle+1 if status=='recovering' and auto<4 and state.get('next_at') is not None and now>=state['next_at'] and now-state['started_at']<86400 else None
    if mode=='manual_recovery':
        if status!='exhausted' or auto!=4: raise ValueError('Manual recovery requires exhausted automatic cycles')
        return cycle+1
    raise ValueError('Unknown recovery mode')

def finish(old,cycle,mode,started,now,run_id,rc,saved,preview):
    auto=4 if mode=='manual_recovery' else min(cycle,4)
    manual=int(old.get('manual_cycles',max(0,int(old.get('cycle',0))-4)))+(mode=='manual_recovery')
    if rc=='0' and preview: status='complete';reason='Preview generated'
    elif rc in ('75','76') and saved:
        status='recovering' if auto<4 and mode!='manual_recovery' else 'exhausted'
        reason='Gemini capacity unavailable' if rc=='75' else 'Cycle execution time limit'
    else: status='blocked';reason='Preview upload failed' if rc=='0' else 'Non-recoverable error or checkpoint restore failed'
    s={'cycle':cycle,'automatic_cycles':auto,'manual_cycles':manual,'mode':mode,'status':status,'reason':reason,'started_at':old.get('started_at',started),'cycle_started_at':started,'finished_at':now,'next_at':now+[1800,3600,7200][auto-1] if status=='recovering' else None,'run_id':str(run_id),'exit_code':rc}
    s['history']=old.get('history',[])+[{k:s[k] for k in ('cycle','mode','status','reason','cycle_started_at','finished_at','run_id','exit_code')}]
    return s

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['automatic','manual_recovery']);p.add_argument('state');a=p.parse_args();c=plan(json.loads(Path(a.state).read_text()),a.mode,time.time());print(c if c is not None else '')
