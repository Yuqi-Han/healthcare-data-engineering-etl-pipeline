WITH ledger AS (
 SELECT run,count(*) AS events,sum(cents) AS gross_cents,
 sum(outcome='Insert') AS inserted,sum(outcome='Correct') AS corrected,
 sum(outcome='Reverse') AS reversed,sum(outcome='Duplicate') AS duplicates,
 sum(outcome='Stale') AS stale,sum(outcome='Hold') AS held,
 sum(change_cents) AS net_cents
 FROM journal GROUP BY run
)
SELECT run,events,gross_cents,inserted,corrected,reversed,duplicates,stale,held,
 late,opening AS opening_cents,net_cents,closing AS closing_cents,
 closing-opening-net_cents AS variance_cents, active AS paid_lines
FROM ledger JOIN batch USING(run) ORDER BY run;
