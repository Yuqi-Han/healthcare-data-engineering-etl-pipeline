# V2 operating guide

## Understand the data

The study starts January 1, 2026. Run numbers 1–90 map to consecutive calendar days. B091 is an April 1 repair. Each batch has a file identity, row count and gross cents. Gross includes repeats, negatives and rejected events. To reconcile paid balances use opening cents plus accepted changes. A correction posts the difference, a reversal retains a zero balance, and an older version cannot restore it. Late counts applied changes with earlier service dates. Arrival delay is a separate simulated measure.

| Input | Grain and rule | Owner |
|---|---|---|
| members.csv | One row per synthetic member. Drop name, phone and email. Retain local decade and two-digit region. | Enrollment |
| eligibility.fw | Six-character key, ten-character effective date, three-character plan. Split the prior interval at the effective date. | Enrollment |
| providers.json | One three-digit directory key with P prefix per initial provider. | Directory |
| reference.db | SQL service code and label vocabulary. | Directory |
| N.psv | Claim versions. Validate schema and totals jointly with XML. | Claims |
| N.xml | Positive corrections and zero reversals. | Claims |
| approval.edi | One simplified APP record granting a specific P99 replacement scope. No X12 implementation. | Directory |

Raw data stays under work/input. The journal stores normalized rows and dispositions. The batch row acts as the persistent checkpoint. The attempt table holds local IDs, status, error class and measured elapsed milliseconds. Local timings are excluded from reproducible public snapshots. Receipt tracks simulated arrival delay. The first failing row rule determines the outcome. Malformed envelopes stop the entire delivery.

## Release and exception controls

| Check | Failure action | Evidence |
|---|---|---|
| Missing sequence, header change or failed manifest | Stop, restore the expected input and resume | attempt, controls.csv |
| Same committed ID with changed bytes | Stop. Investigate at source. Never replace a committed file in place. | batch fingerprint |
| Missing member, provider or plan | Hold until key and service date are verified | holds.csv |
| Invalid date, negative amount, bad version, orphan reversal or conflicting payload | Request a valid replacement from Claims | incidents.csv |
| More than 60 minutes late, volume beyond ±20% or directory count above twice prior mean | Review the first matching alert. Arrival delay takes precedence. | operations.csv |
| Within 24 hours | Track assigned tickets by owner. Beyond 24 hours flag overdue. | sla.csv |
| Unsafe field, known canary, unexpected file or broken join | Block release | test_release.py, verify.py |
| Incorrect winning version or money mismatch | Roll back the affected transaction when detected in load. Withhold the snapshot on final verification failure. | check.sql, bridge.csv |

B004 accounts for 40 directory holds. P99 is missing in the generated snapshot. A separate simulated approval adds the Lab mapping in B091. Replacements retain the line key and increment version. Original events remain immutable. The six phase timestamps are scenario hours after case opening, independent of batch latency. Other tickets are grouped by intake day and reason, aged at the repair date and intentionally unresolved. Never infer actual operational SLA performance. The workflow is local and has no ServiceNow connection.

## Inspect locally

Open work/demo.db with a SQLite client. Example review queries follow.

```sql
SELECT run, seq, version, outcome, cents, change_cents
FROM journal WHERE line='X0040000' ORDER BY run,seq;

SELECT reason, count(*) AS outstanding FROM dead_letter GROUP BY reason;

SELECT run, id, status, elapsed_ms, detail FROM attempt WHERE run=4 ORDER BY id;

SELECT b.run, round(1000.0*b.event_count/nullif(a.elapsed_ms,0),1) AS events_per_second
FROM batch b JOIN attempt a USING(run) WHERE a.status='Committed';

EXPLAIN QUERY PLAN SELECT * FROM journal WHERE line='X0040000';
```

The current line fact references the winning journal row. Coverage uses an inclusive start and exclusive end. The change function closes a prior interval, inserts its successor and updates affected fact keys. The simulation consumes the change feed before claim loads. Later changes to frozen reference files require rebuilding. Service-month totals are restated at the final checkpoint. For Power BI or Tableau, import mart.csv at month × plan × specialty grain, sum paid_cents and divide by 100. Never sum cumulative closing balances. Use bridge.csv separately at batch grain.

## Restart and rollback

One local writer. After a stopped run use python pipeline.py --resume. The loader rechecks earlier identities and skips committed IDs. Locked transactions receive up to two retries. A missing expected file must be restored before resume. Arbitrary new deliveries outside this fixed calendar and retrospective edits of closed batches are unsupported. In benchmark and quick modes pass the same --work location when resuming. A full run replaces the demo database. Use only generated data.

GitHub Pages uses Actions. Both OS checks, browser acceptance, and the container replica job must pass before deployment. The public site contains no write endpoint. Smoke tests verify the ten views, a filtered export and all full downloads. After deployment online.py checks every artifact. On mismatch investigate caching, then revert the offending change and rerun the validated release. Limit Pages to docs. Never publish work or upload the whole Windows kit.

## Optional technical checks

- Run python -m pip install duckdb then python advanced.py to create work/mart.parquet and compare totals.
- With Docker Compose and a disposable alphanumeric ETL_DEMO_PASSWORD environment variable, run docker compose up --build --exit-code-from verify, then docker compose down -v for this disposable project. The PostgreSQL replica is a session-scoped temporary table. No database port is published.
- For browser tests install playwright and its Chromium browser, then run python smoke.py.
- Run python pipeline.py --mode benchmark --work benchmark to test 1,008,000 base lines plus adjustments. Compare execution times on the same hardware. This is a single-machine demonstration.

The surrogate function is predictable by design for reproducibility. It does not anonymize real records. The synthetic canary checks are limited to known patterns. The source generator supplies its own manifests, so independent finance approval would still be required for real reporting.
