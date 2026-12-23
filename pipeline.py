"""Build a fresh demonstration, or resume the persistent store with --resume."""
import json
import sys
from pathlib import Path
from engine import connect, load, sql
from fixtures import generate, write

ROOT = Path(__file__).resolve().parent
WORK = ROOT/'work'
FEED = WORK/'input'
SITE = ROOT/'docs'
DB = WORK/'demo.db'
REPORTS = {
    'bridge':sql('bridge'),
    'mart':'select * from spending order by 1,2,3',
    'holds':"""select run,reason,count(*) as events,min(seq) as example_seq
               from journal where outcome='Hold' group by 1,2 order by 1,3 desc,2""",
    'trace':"""select run,seq,line,version,service,cents,outcome,change_cents
               from journal where line in ('L04000','L03999','L00001','L12000','L12001')
               order by line,run,seq""",
    'controls':"""select run,event_count,source_cents,fingerprint from batch order by run""",
    'recovery':'select * from drill order by step'
}


def state(db):
    return [db.execute('select count(*) from '+t).fetchone()[0] for t in
            ['batch','journal','fact']]+[db.execute('select sum(cents) from fact').fetchone()[0]]


def build(resume=False):
    SITE.mkdir(exist_ok=True)
    if not resume:
        generate(FEED)
        DB.unlink(missing_ok=True)
    elif not DB.exists():
        raise ValueError('Run the full demo first')
    db = connect(DB,FEED)
    db.execute('''create table if not exists drill(step integer primary key, action text,
                 batches integer, events integer, lines integer, paid_cents integer)''')

    def record(i,action):
        with db:
            db.execute('insert into drill values(?,?,?,?,?,?)',(i,action,*state(db)))

    for run in range(1,7):
        if run==4 and not resume:
            before = state(db)
            record(1,'Before B04')
            try:
                load(db,FEED,run,1750)
            except RuntimeError:
                if before!=state(db):
                    raise ValueError('Rollback failed')
                record(2,'Rollback at event 1,750')
            else:
                raise ValueError('Expected interruption')
        print(run,load(db,FEED,run))
        if run==4 and not resume:
            record(3,'Retry B04')
            after = state(db)
            if load(db,FEED,run)!='Skipped' or state(db)!=after:
                raise ValueError('Replay changed state')
            record(4,'Replay B04')
    data = {}
    for name, query in REPORTS.items():
        result = db.execute(query)
        keys = [c[0] for c in result.description]
        rows = result.fetchall()
        write(SITE/(name+'.csv'),[keys]+rows)
        data[name] = [dict(zip(keys,r)) for r in rows]
    db.close()
    page = (ROOT/'template.html').read_text(encoding='utf8')
    payload = json.dumps(data,separators=(',',':')).replace('<','\\u003c')
    (SITE/'index.html').write_bytes(page.replace('__DATA__',payload).encode())


if __name__=='__main__':
    build('--resume' in sys.argv)
