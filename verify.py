"""Cross-check the published evidence against raw controls and a fixture oracle."""
import csv
import json
import sqlite3
from pipeline import DB, SITE, REPORTS, FEED
from fixtures import event
from engine import sql

db = sqlite3.connect(DB)
assert db.execute('pragma integrity_check').fetchone()==('ok',)
assert not db.execute('pragma foreign_key_check').fetchall()
assert db.execute(sql('check')).fetchone()==(0,)
page = (SITE/'index.html').read_text(encoding='utf8')
payload = json.JSONDecoder().raw_decode(page.split('const data=',1)[1])[0]
for name, query in REPORTS.items():
    with (SITE/(name+'.csv')).open(encoding='utf8') as f:
        records = list(csv.DictReader(f))
    assert records and records==[{k:str(v) for k,v in row.items()} for row in payload[name]]
    cursor = db.execute(query)
    assert list(records[0])==[col[0] for col in cursor.description]
    assert [list(row.values()) for row in payload[name]]==[list(row) for row in cursor]
    assert not {'member','provider'} & records[0].keys()
    assert all(not v.startswith(('=','+','@')) for r in records for v in r.values())
bridge = payload['bridge']
assert len(bridge)==6
for row in bridge:
    run = row['run']
    control = json.loads((FEED/f'{run}.json').read_text(encoding='utf8'))
    assert (control['count'],control['cents'])==(row['events'],row['gross_cents'])
    assert row['variance_cents']==0
    assert row['events']==sum(row[k] for k in 'inserted corrected reversed duplicates stale held'.split())
    assert row['held']==sum(r['events'] for r in payload['holds'] if r['run']==run)
    assert row['opening_cents']==(bridge[run-2]['closing_cents'] if run>1 else 0)
# Direct expected values for every fixture key, independent of processing order.
facts = db.execute('select line,version,cents,plan from fact join coverage using(member,start) order by line').fetchall()
assert len(facts)==24000
for i,(key,v,paid,plan) in enumerate(facts,1):
    revised = i<=20000 and (i-1)%4000>=3800
    base = event(i)[-1]
    assert key==f'L{i:05}' and v==1+revised
    assert paid==(0 if revised and i%5==0 else base+825*revised)
    assert plan==['PPO','HMO','EPO'][(i%3500+(i>12000))%3]
for metric,last in [('paid_cents','closing_cents'),('paid_lines','paid_lines')]:
    assert sum(r[metric] for r in payload['mart'])==bridge[-1][last]
a,b,c,d = [list(row.values())[2:] for row in payload['recovery']]
assert a==b and c==d and a!=c
db.close()
print('Verified all 24,000 line versions, service-date plans, controls and six exports.')
