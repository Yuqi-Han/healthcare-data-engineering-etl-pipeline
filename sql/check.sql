-- Reconstruct the latest accepted version independently of the upsert.
WITH ranked AS (
 SELECT j.*, row_number() OVER(PARTITION BY line ORDER BY version DESC) AS pos
 FROM journal j WHERE outcome IN ('Insert','Correct','Reverse')
), expected AS (
 SELECT r.line,r.version,r.member,c.start,r.provider,r.service,r.cents,r.run,r.seq
 FROM ranked r JOIN coverage c ON r.member=c.member
 AND r.service>=c.start AND r.service<c.stop WHERE pos=1
), missing AS (SELECT * FROM expected EXCEPT SELECT * FROM fact),
extra AS (SELECT * FROM fact EXCEPT SELECT * FROM expected)
SELECT (SELECT count(*) FROM missing)+(SELECT count(*) FROM extra);
