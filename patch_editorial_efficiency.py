"""Apply V57.5.2 to the original V57.5.1 test script, without changing production."""
from pathlib import Path
import sys

p = Path(sys.argv[1] if len(sys.argv)>1 else 'test_editorial_efficiency.py')
s = p.read_text(encoding='utf-8')

def replace(old, new):
    global s
    if s.count(old) != 1:
        raise SystemExit('Unexpected source version; no file modified: '+old[:90])
    s = s.replace(old, new, 1)

# Keep the checkpoint version and encryption namespace compatible with V57.5.1.
replace("VERSION='57.5.1'; LIMIT=48;", "VERSION='57.5.1'; PATCH_VERSION='57.5.2'; LIMIT=48;")
replace("SCOUT=RULE+", "MATCH_REPAIR=MATCH+''' 每個 focus ID 必須有一列 reviews。same_event、partial_coverage、related_only 必須至少有一個 match，每個 match 必須引用該 A 與該 B 自己的 source_ids；同一列不得重複 B key。無法提供依據時使用 uncertain 並說明原因，不得猜測來源 ID。no_match 必須使用空 matches。只輸出完整 JSON。'''\nSCOUT=RULE+")
replace("    def log(self,original,model,payload,key,stage):", '''    def match_batch(self, name, batch):
        # Reuse an exact, previously validated task if present; otherwise use
        # smaller focus batches with the complete comparison catalog.
        data={'focus':batch,'catalog':self.cat}
        old_key=name+':'+sha(canonical([MATCH,data]))
        if old_key in self.s['tasks']:
            return validate_match(self.s['tasks'][old_key],data)['reviews']
        result=[]
        for n,part in enumerate(chunks(batch,6)):
            d={'focus':part,'catalog':self.cat}
            result+=self.call(name+'_repair_'+str(n),MATCH_REPAIR,d,validate_match)['reviews']
        exact(result,'id',[x['id'] for x in batch])
        return result
    def log(self,original,model,payload,key,stage):''')
replace("self.out['event_matches']+=self.call('match_'+str(n),MATCH,{'focus':b,'catalog':self.cat},validate_match)['reviews'];self.write()", "self.out['event_matches']+=self.match_batch('match_'+str(n),b);self.write()")
replace("'version':VERSION,'complete':self.stop", "'version':PATCH_VERSION,'checkpoint_version':VERSION,'complete':self.stop")
replace("    def test_scout_scope(self):", '''    def test_match_batch_reuses_cache(self):
        a=Audit.__new__(Audit); a.cat=[]; b=[{'id':'A1','source_ids':[1]}]
        data={'focus':b,'catalog':[]}; v={'reviews':[{'id':'A1','status':'no_match','matches':[],'reason':'no evidence'}]}
        a.s={'tasks':{'match_0:'+sha(canonical([MATCH,data])):v}}
        with patch.object(a,'call',side_effect=AssertionError('unexpected request')):
            self.assertEqual(a.match_batch('match_0',b),v['reviews'])
    def test_match_batch_splits_without_dropping_ids(self):
        a=Audit.__new__(Audit); a.cat=[]; a.s={'tasks':{}}
        b=[{'id':'A'+str(i),'source_ids':[i]} for i in range(12)]
        def fake(name,prompt,data,validator):
            self.assertEqual(prompt,MATCH_REPAIR); self.assertEqual(len(data['focus']),6)
            return validator({'reviews':[{'id':x['id'],'status':'uncertain','matches':[],'reason':'insufficient evidence'} for x in data['focus']]},data)
        with patch.object(a,'call',side_effect=fake) as call:
            self.assertEqual([x['id'] for x in a.match_batch('match_2',b)],[x['id'] for x in b]); self.assertEqual(call.call_count,2)
    def test_scout_scope(self):''')
compile(s,str(p),'exec')
p.write_text(s,encoding='utf-8')
print('V57.5.2 patch applied; run python test_editorial_efficiency.py --self-test')
