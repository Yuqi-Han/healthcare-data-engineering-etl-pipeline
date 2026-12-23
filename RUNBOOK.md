# Operations and data contracts

## Daily review sequence for a monthly delivery

1. Check the ordered batch ID, header, row count and signed gross cents against the supplied manifest. Stop on missing batches, unexpected columns, malformed amounts or changed bytes under a committed ID. A file digest identifies a replay. The generator supplies both files, so these controls demonstrate transfer checks only.
2. Examine the journal. Each row receives the first applicable outcome. The sequence is one-based after the header. Use the run and sequence to find evidence locally. The public queue reports counts and one sample sequence per reason. Only five synthetic line histories appear in the public trace.
3. Compare the opening balance plus accepted net change to the closing balance. Check the independent SQL reconstruction, referential integrity, service-date plan oracle and reporting totals. Withhold the snapshot on any discrepancy.
4. Route held events to their owners. Record the batch, sequence, reason, owner, investigation and replacement reference in a separate ticket. Recheck the relevant key or amount. Use a new delivery for corrections. Never overwrite a committed file. This exercise stops at triage and does not connect to a ticketing service.
5. After a transaction failure, verify that counts and payment totals match the previous commit. Retry the same file. A second replay must leave counts and totals unchanged. See the [observed drill](docs/recovery.csv). Run the full build for a fresh demonstration, or use resume against an intact completed build. A real process crash that interrupts the demonstration itself may require rebuilding the scripted drill.

| First failing check | Suggested owner | Evidence for release |
|---|---|---|
| Unknown provider | Directory steward | Matching key in an approved directory snapshot |
| Unknown member or coverage gap | Enrollment operations | Valid coverage on the service date |
| Negative payment or orphan reversal | Claims operations | Valid replacement amount or linked original |
| Same version, different payload | Source engineering | Confirmed new version and audit reference |
| Invalid key or date | Feed owner | Corrected contract and successful validation |

## Grain and field lineage

| Source | Destination | Rule |
|---|---|---|
| coverage.csv · member, start, stop, plan | coverage | Two nonoverlapping type 2 periods per fictional member. Start inclusive, stop exclusive. A changed snapshot requires rebuilding. |
| providers.json · id, specialty | provider | One specialty per synthetic directory key |
| N.psv · line, version, member, provider, service, cents | journal | One source event per run and sequence, including holds |
| N.json · count, cents | batch | Totals before any deduplication, including invalid amounts |
| journal · accepted rows | fact | Highest accepted version per line. Zero keeps a reversal marker. The first valid version wins a tie. |
| fact · member, start, provider, service, cents | spending | Join coverage by historical key and provider by ID. Sum positive cents by service month, plan and specialty. |
| journal + batch | bridge.csv | Count each outcome once. Late is a subset of applied events with service month before the batch month. |
| drill | recovery.csv | Four sampled states, including all fact lines and the paid balance |

## Inspect the local database

Open work/demo.db in a SQLite client. The example below shows how a stale record is prevented from restoring payment.

```sql
SELECT run, seq, line, version, cents, outcome, change_cents
FROM journal WHERE line='L04000' ORDER BY run, seq;

SELECT reason, count(*) AS held
FROM journal WHERE run=4 AND outcome='Hold'
GROUP BY reason ORDER BY held DESC;

SELECT service_month, plan, sum(paid_cents)/100.0 AS paid_usd
FROM spending GROUP BY service_month, plan ORDER BY 1,2;
```

For BI exploration import [mart.csv](docs/mart.csv) as a separate aggregate table. Divide SUM(paid_cents) by 100. Filter on plan or specialty. Compare the grand total to the final closing balance. Never sum closing snapshots across runs or join aggregate files on month alone.

## Publication and limitations

Pages serves main /docs. Only the static HTML and six CSVs belong there. The report has no write endpoint, user uploads, analytics trackers or external script dependencies. The public repository also contains code and a preview image. Review changes before merging because branch publication is independent of CI. For rollback, revert the offending commit and verify the last known snapshot and all six downloads.

This fixture uses one writer, small in-memory files, fixed 2026 monthly IDs and frozen dimensions. It skips older versions even if their payload differs. The reference files are pre-versioned, with no automatic detection of historical corrections. Real use would require authenticated feeds, source-specific contracts, access controls, protected storage, retention policies, orchestration, independent finance controls and operational approvals. Do not point this demonstration at real data.
