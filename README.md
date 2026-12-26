# Healthcare Data Engineering & ETL Pipeline

[Yuqi Han](https://github.com/Yuqi-Han) · **05 / Data engineering** · Synthetic study · [Read-only demo](https://yuqi-han.github.io/healthcare-data-engineering-etl-pipeline/)

### V2 · Privacy controls, incident resolution and recovery

[**Open the read-only monitor**](https://yuqi-han.github.io/healthcare-data-engineering-etl-pipeline/) · [Excel evidence](docs/audit.xlsx) · [Operating guide](RUNBOOK.md) · [Release checks](https://github.com/Yuqi-Han/healthcare-data-engineering-etl-pipeline/actions/workflows/checks.yml)

**Can a balanced payment file still have unresolved quality issues?** Yes. This synthetic payer simulation reconciled **$47,155,442.75** across 107,902 paid lines while **630 events** remained on hold. Release the accepted-line balance with that scope clearly labeled. Keep unresolved events out of the reporting mart.

## Dashboard walkthrough

Compare **Incidents**, **Recovery** and **Reconciliation**. A balanced ledger can still leave unresolved events in quarantine.

[![Claims ETL walkthrough, with numbered steps and captions](https://raw.githubusercontent.com/Yuqi-Han/Yuqi-Han/main/assets/p5.gif)](https://yuqi-han.github.io/healthcare-data-engineering-etl-pipeline/)

<details>
<summary>Static preview</summary>

![Healthcare ETL monitor with cumulative balances, review queue and batch controls](overview.png)

</details>


## Three investigations to try

1. **Find the directory gap.** Filter Overview to B004. Unknown provider events rose from 8 to 40. In Incidents, filter to Closed. One directory approval covered 80 P99 events across six files. B091 applied $32,285.20 in accepted replacements. This is simulated payment movement, not savings. [Reprocessing evidence](docs/reprocessing.csv)
2. **Test the privacy boundary.** The intake contract drops names, emails and phones. Member surrogates stay local. Run the contract and export mutation tests to see unexpected fields and seeded identifiers stop publication. [Test cases](test_release.py)
3. **Restart a failed delivery.** Recovery shows the B004 interruption after 50 events. Steps 1 and 2 match, as do steps 3 and 4. The commands below also exit after three files and resume in a separate process. [Recovery evidence](docs/recovery.csv)

| Standard study | Observed result |
|---|---:|
| Daily files plus approved repair | 90 + 1 |
| Events including replacement versions | 110,038 |
| Inserts / corrections / reversals | 108,080 / 712 / 178 |
| Duplicate / stale | 270 / 88 |
| Held at intake / revalidated / still held | 710 / 80 / 630 |
| Late daily deliveries (simulated) | 5 |
| Batches with nonzero payment variance | 0 |

## Reproduce with Python 3.12

Run from the repository root. On Windows, use `py -3.12` in place of `python` if needed. The checked-in dashboard also opens offline without Python.

```bash
python -m pip install -r requirements.txt
python -m unittest -v
python pipeline.py --stop-after 3
python pipeline.py --resume
python verify.py
```

A fresh run recreates the demonstration database and generated inputs under work/. Resume verifies previous deliveries before processing remaining batches. Open **docs/index.html**. For a smaller separate run use `python pipeline.py --mode quick --work quick`. Benchmark mode uses 11,200 base lines per day. Keep generated files local.

## Architecture

```mermaid
flowchart TD
 A[Seven synthetic feeds] --> B[Schema and manifest checks]
 B --> C[Minimize and tokenize]
 C --> D[Journal and batch checkpoints]
 D --> E[Quarantine and approval]
 E --> F[Versioned repair]
 F --> D
 D --> G[Current facts and historical plans]
 G --> H[SQL reconciliation and reporting mart]
 H --> I[Privacy and release checks]
 I --> J[Static dashboard and downloads]
 H --> K[Parquet and PostgreSQL checks]
```

| Engineering question | Evidence |
|---|---|
| How are source changes handled? | [Contracts](contracts.json), [synthetic inputs](feeds.py), [orchestration](pipeline.py) |
| Which versions change payments? | [Transaction logic](engine.py), [independent reconstruction](sql/check.sql), [payment bridge](sql/bridge.sql) |
| How do I investigate an alert? | [Window queries](sql/operations.sql), [incident history](docs/remediation.csv), [SLA breakdown](docs/sla.csv) |
| Can I load this into BI? | [Star joins](sql/mart.sql), [service-month mart](docs/mart.csv), [download schema](exports.json) |
| How are releases checked? | [Test workflow](.github/workflows/checks.yml), [verification](verify.py), [online comparison](online.py) |

**Scope.** Independent portfolio study by Yuqi Han. All inputs, incidents, approvals and service levels are simulated. No employer systems, patient records, live financial transactions or certifications are involved. [What changed in V2](CHANGELOG.md)

---

**Related studies** · [Lakehouse](https://github.com/Yuqi-Han/healthcare-cloud-data-platform) · [Quality & masking](https://github.com/Yuqi-Han/healthcare-data-quality-framework) · [Data catalog](https://github.com/Yuqi-Han/healthcare-data-governance-catalog)

[Back to Yuqi Han’s portfolio](https://github.com/Yuqi-Han)
