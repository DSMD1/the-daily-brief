"""One-slot controlled diagnostic; no publishing, no retries, no section-editor calls.
Uses the V53 verified capture and HTTP diagnostic helpers unchanged.
"""
import copy
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import test_chief_workload as base

REPORT = Path('gemini_controlled.json')
EXPECTED_HASH = '0b824b4cd1fc0f2c1c5ebe2a41b48e83ad8dcecfb1edc1ea03fcfa9dcbd42011'

# The same substantive rules as V52, in a different order and layout.
REPHRASED = f'''角色：總編輯。任務：整合各專題編輯推薦。
輸出規格：只輸出 JSON，格式 {{"events":[{{"source_ids":[1,2],"tags":["國際"],"title":"繁體中文標題"}}]}}。
來源規則：只用候選中的實際來源 ID；每事件 1 至 3 個來源；來源 ID 不可重複使用。跨語言合併同一事件。依來源實際報道保留消息歸因及確定程度，不因來源數不足或敏感性自動排除，不將推論當事實。
編輯選擇：保留具獨立閱讀價值的文化、娛樂、體育及區域新聞，不要只留下政治經濟頭條。無分類固定配額；全站安全上限 {base.editor.MAX_EVENTS} 件，不必硬湊。
排序：首頁前 10 件按每日 catch-up 價值排序，兼顧重要性、話題性及多元性；其餘按閱讀價值排序。
標籤：可多個，只可用 {base.editor.TAGS}。標題使用繁體中文。'''


def hash_body(body):
    return hashlib.sha256(base.encoded(body)).hexdigest()


def persist(report):
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')


def norm(title):
    return re.sub(r'\W+', '', title.casefold())


def alternate_data(original, articles):
    """New real headlines, no LLM proposal generation; conservative exact-title grouping.
    Preserve the number of proposals per section when possible; never invent source links.
    This is a proxy, not an equivalent specialist-editor output.
    """
    excluded = {norm(s['title']) for s in original['sources']}
    wanted = Counter(p['section'] for p in original['proposals'])
    groups = {}
    for article in articles:
        title = article.get('title', '')
        name = article.get('source', '')
        date = article.get('published_at', '')
        url = article.get('url', '')
        k = norm(title)
        if not k or k in excluded or not name or not date or not url.startswith(('http://','https://')):
            continue
        tags = [t for t in article.get('candidate_tags', [article.get('category')]) if t in base.editor.TAGS]
        if not tags:
            continue
        g = groups.setdefault(k, [])
        if any(x['source'].casefold() == name.casefold() or x['url'] == url for x in g):
            continue
        g.append({'title':title,'source':name,'date':date,'summary':str(article.get('summary',''))[:240],'tags':tags,'url':url})
    sources, proposals, taken = [], [], set()
    for section, target in wanted.items():
        candidates = [(k,g) for k,g in groups.items() if k not in taken and any(section in s['tags'] for s in g)]
        # Prefer groups with independent publisher corroboration, then collector order.
        candidates.sort(key=lambda x: -min(3,len(x[1])))
        for k,g in candidates[:target]:
            taken.add(k); ids = []
            for source in g[:3]:
                row = {key:val for key,val in source.items() if key != 'url'}
                row['id'] = len(sources)+1
                ids.append(row['id']); sources.append(row)
            proposals.append({'id':len(proposals)+1,'section':section,'title':g[0]['title'],
                              'reason':'由最新 RSS 候選資料抽取；待總編輯判斷閱讀價值。','source_ids':ids})
    if len(proposals) < 10:
        raise RuntimeError('Too few different real news proposals for diagnostic D')
    return {'proposals':proposals,'sources':sources}


def collect_alternate(original):
    collector = Path('collect_news_v2.py').resolve()
    with TemporaryDirectory(prefix='v54-fresh-') as tmp:
        subprocess.run([sys.executable,str(collector)],cwd=tmp,check=True,timeout=300)
        raw = json.loads((Path(tmp)/'raw_news.json').read_text(encoding='utf-8'))
    return alternate_data(original, raw['articles']), raw.get('collected_at')


def main():
    key = os.environ.get('GEMINI_API_KEY')
    if not key:
        raise RuntimeError('Missing GEMINI_API_KEY')
    slot = os.environ['EXPERIMENT_SLOT']
    report = {'version':'V54','slot_hkt':slot,'source_run_id':os.environ.get('RESUME_ID'),
              'started_utc':datetime.now(timezone.utc).isoformat(),'model':base.MODEL,
              'no_retry':True,'no_fallback':True,'results':[]}
    persist(report)
    captured = base.capture()
    data = captured['data']
    full = base.payload(captured['prompt'],data,captured['limit'])
    report.update(original_sha256=hash_body(full),expected_sha256=EXPECTED_HASH,
                  original_proposals=len(data['proposals']),original_sources=len(data['sources']))
    persist(report)
    if hash_body(full) != EXPECTED_HASH:
        raise RuntimeError('Original request differs from V53; refusing API calls')
    rephrased = base.payload(REPHRASED,data,captured['limit'])
    probe = {'contents':[{'parts':[{'text':'Reply with OK only.'}]}],'generationConfig':{'maxOutputTokens':128}}
    cases = [('A_health',probe,None),('B_original',full,data),('C_rephrased',rephrased,data)]
    try:
        alternate, collected = collect_alternate(data)
        report['alternate'] = {'method':'fresh RSS, deterministic title grouping, no section AI',
                               'collected_at':collected,'proposal_count':len(alternate['proposals']),
                               'source_count':len(alternate['sources']),
                               'section_counts':dict(Counter(p['section'] for p in alternate['proposals'])),
                               'original_section_counts':dict(Counter(p['section'] for p in data['proposals'])),
                               'exact_normalized_title_overlap':len({norm(s['title']) for s in data['sources']} & {norm(s['title']) for s in alternate['sources']})}
        cases.append(('D_fresh_rss_proxy',base.payload(captured['prompt'],alternate,captured['limit']),alternate))
    except (RuntimeError, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
        report['alternate'] = {'outcome':'skipped','error_type':type(e).__name__}
        print('D skipped: fresh RSS preparation failed:',type(e).__name__,flush=True)
    # Rotate actual-workload order to reduce systematic order effects. A always first.
    order={'07:10':['B_original','C_rephrased','D_fresh_rss_proxy'],
           '15:10':['C_rephrased','D_fresh_rss_proxy','B_original'],
           '23:10':['D_fresh_rss_proxy','B_original','C_rephrased']}
    by_name={c[0]:c for c in cases}
    cases=[cases[0]]+[by_name[n] for n in order[slot] if n in by_name]
    report['planned_order']=[c[0] for c in cases]; persist(report)
    last=0
    for label,body,context in cases:
        time.sleep(max(0,15-(time.monotonic()-last))); last=time.monotonic()
        row=base.call(label,body,key,context)
        report['results'].append(row); persist(report)
        print(json.dumps(row,ensure_ascii=False),flush=True)
        if row.get('http') in (400,401,403,404,429):
            report['stopped_reason']=f"HTTP {row['http']}: configuration/access/quota; no further calls"
            break
    report['finished_utc']=datetime.now(timezone.utc).isoformat(); persist(report)

if __name__ == '__main__':
    main()
