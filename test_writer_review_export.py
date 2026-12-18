"""V58.2.3 offline editorial review export. Never calls AI or publishes."""
import argparse, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import edit_news_v2 as engine
import test_writer_handoff as handoff
import test_writer_paired as paired

VERSION='58.2.3'
need=paired.need
sha=paired.sha
canonical=paired.canonical

def collect(d,state,report):
    expected=sha(canonical([paired.VERSION,d,paired.SELECT,paired.WRITER,paired.REVIEW,paired.MODELS,paired.TOKENS,paired.LIMIT]))
    need(state['digest']==expected==report['input_sha256'] and state['version']==paired.VERSION and report['version']==paired.VERSION and report['complete'] is True and report['publication_authorized'] is False,'Invalid completed state')
    need(state['diagnostics']==report['diagnostics'],'Diagnostic mismatch')
    tasks=state['tasks'];used=set();rows=[];unique=0
    def get(name,prompt,data,validate,models):
        x=tasks[name]
        need(x['fingerprint']==sha(canonical([name,prompt,data,paired.TOKENS,0.2])) and x['model'] in models,'Task fingerprint/model mismatch')
        used.add(name)
        return validate(x['response']),x['model']
    for idx,t in enumerate(d['tasks']):
        k=t['event_key']
        details,sm=get(k+'_select',paired.SELECT,paired.select_input(t),lambda v:paired.decode_select(v,t),paired.MODELS)
        a=paired.payload(t,[]);c=paired.payload(t,details)
        inputs={'A':a,'C':c};order=('A','C') if idx%2==0 else ('C','A')
        first,second=order;drafts={};models={}
        drafts[first],models[first]=get(k+'_write_'+first,paired.WRITER,inputs[first],lambda v:paired.validate_story(v,t),paired.MODELS)
        unique+=1
        reused=a==c
        if reused:
            need(tasks[k+'_reuse']=={'model':models[first],'arm':first},'Reuse mismatch')
            used.add(k+'_reuse');drafts[second]=drafts[first];models[second]=models[first];review=None
        else:
            drafts[second],models[second]=get(k+'_write_'+second,paired.WRITER,inputs[second],lambda v:paired.validate_story(v,t),(models[first],))
            unique+=1
            mapping={'X':order[1],'Y':order[0]}
            rv,rm=get(k+'_review',paired.REVIEW,{label:{'draft':drafts[arm],'evidence':inputs[arm][0]['evidence']} for label,arm in mapping.items()},paired.validate_review,paired.MODELS)
            review={'model':rm,'preference':mapping.get(rv['preference'],'tie'),'reason':rv['reason'],'arms':{arm:rv[label] for label,arm in mapping.items()}}
        # Include exact writer inputs, selection rationale, original source-local candidates
        # for scope audit; private repository only.
        rows.append({'event_key':k,'article_id':t['article_id'],'article_plan':t['article_plan'],
                     'claims':t['claims'],'prior_flags':t['prior_flags'],'detail_sources':t['detail_sources'],
                     'selection':tasks[k+'_select']['response'],'selection_model':sm,
                     'selected_details':details,'writer_inputs':inputs,'drafts':drafts,
                     'writer_models':models,'identical_input_reused':reused,'model_review':review})
    need(used==set(tasks),'Unexpected saved tasks')
    need(unique==11 and len(rows)==6 and sum(len(t['selected_details']) for t in rows)==29,'Pilot census mismatch')
    # Independently reconstruct public report with existing metadata-only function.
    with tempfile.TemporaryDirectory() as tmp,patch.object(paired,'CACHE',Path(tmp)),patch.object(engine,'ATTEMPTS',report['api_attempts']):
        engine.atomic_json(Path(tmp)/'source-private-paired-state.json',state)
        pilot=paired.Pilot(d);pilot.stop='complete'
        need(pilot.public()==report,'Public report reconstruction mismatch')
    return {'version':VERSION,'paired_run_id':49491107085,'preparation_run_id':49463352011,
            'input_sha256':expected,'prepared_sha256':sha(canonical(d)),
            'unique_drafts':unique,'events':rows,'api_requests':0,'publication_authorized':False,
            'editorial_review_complete':False}

def export(root,out):
    root=Path(root);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    p=root/'preparation';w=root/'paired'
    with tempfile.TemporaryDirectory() as tmp:
        a=Path(tmp)/'prep';b=Path(tmp)/'paired'
        handoff.restore(p/'checkpoint.bin',a);handoff.restore(w/'checkpoint.bin',b)
        d=handoff.read(a/'source-private-writer-detail-preparation.json')
        pr=handoff.read(p/'writer-detail-preparation-report.json')
        report=handoff.read(w/'writer-paired-report.json')
        state=handoff.read(b/'source-private-paired-state.json')
        paired.check_input(d,pr)
        result=collect(d,state,report)
        # Only the private archive receives this file or copies of the sealed inputs.
        engine.atomic_json(out/'editorial-review.json',result)
        import shutil
        for src,name in [(p/'checkpoint.bin','preparation-checkpoint.bin'),(w/'checkpoint.bin','paired-checkpoint.bin'),
                         (p/'writer-detail-preparation-report.json','preparation-report.json'),(w/'writer-paired-report.json','paired-report.json')]:
            shutil.copyfile(src,out/name)
        manifest={'version':VERSION,'event_count':6,'unique_drafts':11,'api_requests':0,'publication_authorized':False,
                  'files':{f.name:{'sha256':sha(f.read_bytes()),'bytes':f.stat().st_size} for f in sorted(out.iterdir())}}
        engine.atomic_json(out/'manifest.json',manifest)
    print('Private review bundle prepared: 6 events, 11 unique drafts, 0 AI requests.')

class Tests(unittest.TestCase):
    def test_private_export_rejects_incomplete(self):
        with self.assertRaises((ValueError,KeyError)):collect({}, {}, {'complete':False})
    def test_hash_rejects_wrong_state(self):
        with self.assertRaises(ValueError):collect({}, {'digest':'wrong'}, {'input_sha256':'wrong'})

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true')
    p.add_argument('--input');p.add_argument('--output');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:export(a.input,a.output)
        except Exception as e:
            # Never print exception text containing private source/response content.
            print('Private export failed:',type(e).__name__)
            raise SystemExit(1)
