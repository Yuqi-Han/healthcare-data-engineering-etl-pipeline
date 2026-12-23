PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS coverage(
 member TEXT, start TEXT, stop TEXT, plan TEXT NOT NULL,
 PRIMARY KEY(member,start), CHECK(start<stop)
);
CREATE TABLE IF NOT EXISTS provider(id TEXT PRIMARY KEY, specialty TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS batch(
 run INTEGER PRIMARY KEY, fingerprint TEXT, event_count INTEGER, source_cents INTEGER,
 opening INTEGER, delta INTEGER, closing INTEGER, active INTEGER, late INTEGER
);
CREATE TABLE IF NOT EXISTS journal(
 run INTEGER REFERENCES batch DEFERRABLE INITIALLY DEFERRED, seq INTEGER,
 line TEXT, version INTEGER, member TEXT, provider TEXT, service TEXT, cents INTEGER,
 outcome TEXT, reason TEXT, change_cents INTEGER,
 PRIMARY KEY(run,seq)
);
CREATE INDEX IF NOT EXISTS history ON journal(line,version);
CREATE TABLE IF NOT EXISTS fact(
 line TEXT PRIMARY KEY, version INTEGER, member TEXT, start TEXT, provider TEXT REFERENCES provider,
 service TEXT, cents INTEGER CHECK(cents>=0), run INTEGER, seq INTEGER,
 FOREIGN KEY(member,start) REFERENCES coverage, FOREIGN KEY(run,seq) REFERENCES journal
);
CREATE VIEW IF NOT EXISTS spending AS
 SELECT substr(f.service,1,7) AS service_month,c.plan,p.specialty,
 count(*) AS paid_lines,sum(f.cents) AS paid_cents
 FROM fact f JOIN coverage c USING(member,start) JOIN provider p ON p.id=f.provider
 WHERE f.cents>0 GROUP BY 1,2,3;

CREATE TABLE IF NOT EXISTS dim_member(member TEXT PRIMARY KEY,age_band TEXT,region TEXT);
CREATE TABLE IF NOT EXISTS dim_service(code TEXT PRIMARY KEY,label TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS dim_date(service TEXT PRIMARY KEY,month TEXT);
CREATE TABLE IF NOT EXISTS dim_plan(plan TEXT PRIMARY KEY);
CREATE VIEW IF NOT EXISTS dim_provider AS SELECT * FROM provider;
CREATE VIEW IF NOT EXISTS dim_enrollment AS SELECT *,stop='9999-12-31' AS current_flag FROM coverage;
CREATE VIEW IF NOT EXISTS fact_claim_line AS SELECT * FROM fact;
CREATE VIEW IF NOT EXISTS fact_claim_adjustment AS SELECT * FROM journal WHERE outcome IN ('Correct','Reverse');
CREATE TABLE IF NOT EXISTS attempt(id INTEGER PRIMARY KEY,run INTEGER,status TEXT,elapsed_ms INTEGER,detail TEXT);
CREATE TABLE IF NOT EXISTS receipt(run INTEGER PRIMARY KEY,lag INTEGER);
CREATE TABLE IF NOT EXISTS drill(step INTEGER PRIMARY KEY,action TEXT,batches INTEGER,events INTEGER,lines INTEGER,paid_cents INTEGER);
CREATE TABLE IF NOT EXISTS registry(name TEXT PRIMARY KEY,digest TEXT);
CREATE TABLE IF NOT EXISTS ticket(id TEXT,phase INTEGER,status TEXT,hours INTEGER,owner TEXT,evidence TEXT,PRIMARY KEY(id,phase));
CREATE INDEX IF NOT EXISTS outcome_queue ON journal(outcome,reason,run);
CREATE VIEW IF NOT EXISTS dead_letter AS SELECT j.* FROM journal j WHERE outcome='Hold'
 AND NOT EXISTS(SELECT 1 FROM fact f WHERE f.line=j.line AND f.version>j.version);
