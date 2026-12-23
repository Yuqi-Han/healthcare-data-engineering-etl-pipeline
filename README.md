# Healthcare Data Engineering & ETL Pipeline

[**Open the read-only monitor**](https://yuqi-han.github.io/healthcare-data-engineering-etl-pipeline/) · [Payment bridge](docs/bridge.csv) · [Recovery evidence](docs/recovery.csv) · [Operating guide](RUNBOOK.md) · [CI results](https://github.com/Yuqi-Han/healthcare-data-engineering-etl-pipeline/actions)

**Can a payer publish an accurate paid balance when files arrive twice, adjustments arrive late and one load fails halfway through?** This Python and SQLite case study follows six monthly deliveries from source controls to a reporting mart. All records are fictional. The results describe this simulation only.

![Healthcare ETL monitor showing batch balances and exceptions](overview.png)

## What the run showed

| Measure | Result | Interpretation |
|---|---:|---|
| Delivered events | 25,507 | One disposition for every source row |
| Applied versions | 25,000 | 24,000 inserts, 800 corrections and 200 reversals |
| Ignored events | 280 | 180 identical versions and 100 older versions |
| Held for review | 227 | Excluded from published payment totals |
| Current paid lines | 23,800 | Another 200 remain in the fact table at zero |
| Closing paid balance | $10,407,785.00 | All six opening-to-closing differences were zero |

**Decision.** Release the reconciled balance for accepted lines with an exception note. Keep the 227 held events out of payment reporting pending review. In B04, unknown providers rose from 8 to 40. Reconcile the directory snapshot with the sender before requesting replacements. The spike is deliberately seeded. It does not establish a cause.

**Try the dashboard.** Choose B04 on Overview. Compare the four snapshots under Recovery. In Line history, select L03999 to see why the second version adds only $8.25. Compare L04000, where an older record arrives after a reversal. Warehouse reports by service month and can change after later deliveries.

## Architecture

```mermaid
flowchart LR
    A[Claims PSV and controls] --> B[Batch validation]
    C[Coverage CSV] --> D[Effective dated lookup]
    E[Provider JSON] --> D
    B --> D
    D --> F[Event journal]
    F --> G[Review queue]
    F --> H[Current fact]
    H --> I[Service month mart]
    I --> J[Static reports]
    G --> J
```

- [Generator](fixtures.py) creates a reproducible file drop. [Loader](engine.py) uses ordered commits, immutable file identities and a transaction per batch.
- [Schema](sql/schema.sql) keeps member coverage history and a current line fact. A separate [SQL reconstruction](sql/check.sql) compares winning versions to the fact in both directions.
- [Bridge](sql/bridge.sql) separates gross delivery controls from payment movement. [Verification](verify.py) compares every line to the fixture rules and every CSV to the database and dashboard.
- [Operating guide](RUNBOOK.md) covers ownership, release checks, lineage, SQL examples and limitations.

## Reproduce locally

Use Python 3.12 with the standard library. Run from the repository root. On Windows, substitute `py -3.12` for `python` if needed.

```bash
python -m unittest -v
python pipeline.py
python pipeline.py --resume
python verify.py
```

Open **docs/index.html** in a browser. A full run rebuilds **work/demo.db** and regenerates the demonstration files. Resume checks the existing files and skips committed deliveries. The database and input files stay local. To run only the browser checks, install Playwright and Chromium as shown in [CI](.github/workflows/checks.yml), then run `python smoke.py`.

## Scope

Independent portfolio project by Yuqi Han. This is a local batch implementation with a static reporting layer. It demonstrates data governance and validation decisions around a healthcare ETL workflow. No client systems, patient records, production credentials, live claims feeds or regulatory certifications are involved. Use only the supplied synthetic generator.
