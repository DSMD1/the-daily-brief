"""Create a standalone V2 browser preview; never deploy or call AI."""
import argparse, json
from pathlib import Path
from datetime import date

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def validate(data):
    if data.get('schema_version')!=2 or not isinstance(data.get('stories'),list):
        raise ValueError('Expected V2 edition')
    date.fromisoformat(data['date'])
    if not all(isinstance(s,dict) and isinstance(s.get('title'),str) for s in data['stories']):
        raise ValueError('Invalid stories')
    return data

def incomplete(data):
    return data.get('publication',{}).get('status') in ('recovering','partial','unavailable')

def build(template,current,previous,output):
    validate(current)
    if previous is not None:
        validate(previous)
        if incomplete(previous) or not previous['stories'] or previous['date']>current['date']:
            raise ValueError('Previous edition must be complete and not newer than current')
        if previous.get('publication',{}).get('synthetic_test') and not current.get('publication',{}).get('synthetic_test'):
            raise ValueError('Cannot mix simulated previous edition with actual edition')
    # JSON script data must never contain a literal closing script tag.
    payload=json.dumps({'current':current,'previous':previous},ensure_ascii=False).replace('&','\\u0026').replace('<','\\u003c').replace('>','\\u003e')
    html=Path(template).read_text(encoding='utf-8')
    marker='</main><script>'
    if html.count(marker)!=1: raise ValueError('Unexpected template')
    html=html.replace(marker,'</main><script id="edition-bundle" type="application/json">'+payload+'</script><script>',1)
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(html,encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('current');p.add_argument('output');p.add_argument('--previous');p.add_argument('--template',default='magazine_preview.html');a=p.parse_args()
    build(a.template,read(a.current),read(a.previous) if a.previous else None,a.output)
