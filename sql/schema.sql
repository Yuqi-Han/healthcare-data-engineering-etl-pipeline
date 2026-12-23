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
