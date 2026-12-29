# Market Data Reconciliation Pipeline - NSE and yfinance

## Offline demo

From the repository root in a clean Python 3.12 environment, run

```powershell
python -m pip install pandas==2.2.3 numpy==2.3.5
python -m unittest discover -s tests -v
python scripts/demo.py
```

The demo uses a temporary directory and synthetic prices. No AWS account, provider login or private files are needed. It checks 100 symbol/date keys, compares all four reports byte for byte on replay, then exercises missing input and a close above the daily high. The 24 original tests are supplemented by nine staged NSE tests, seven input tests one snapshot test and five operations tests.

The staged contract requires canonical uppercase symbols, ISO dates, EQ rows, finite positive prices, valid daily ranges and positive whole-share volume. A provider disagreement can still be a valid observation. An internally impossible bar stops processing.

The runner acquires a nonblocking OS file lock before touching reports. Use one runner per checkout. It invalidates the previous manifest before file checks, validates a pending manifest, then publishes latest_report_manifest.json by rename after the selected stages succeed. Ignore pending files and orphaned CSVs. Standalone producer runs bypass this final publication gate.

## Data lineage and corrections

```mermaid
flowchart TD
  A[Raw CSV] --> B{Headers and dates}
  B -->|reject| C[Quarantine]
  B -->|accept| D[Validated version]
  D --> E[NSE equity checks]
  D --> F[Optional S3 archive]
  G[Yahoo staged CSV] --> H[Yahoo checks]
  E --> I[Reconcile by date and symbol]
  H --> I
  I --> J[Validate four reports]
  J --> K[Publish manifest]
  K --> L[Optional PostgreSQL history]
```

A batch with quarantined files exits unsuccessfully. Every DATE1 must agree with the filename. Fix the input and rerun. Unchanged local copies are skipped. A changed file with the same name first archives the previous valid bytes under validated/revisions by SHA-256. Restage the affected dates and rerun reconciliation. Canonical S3 keys stay immutable. Use the separate revision prefix for reviewed corrections. Keep raw inputs immutable during a run and review differences before distribution.

### Optional PostgreSQL 16

After a successful pipeline run in this checkout, use a dedicated empty local database with libpq connection settings (PGHOST, PGDATABASE and PGUSER). Keep credentials outside the repository. The offline demo deletes its own temporary outputs. To reproduce the warehouse demo, use a fresh disposable checkout with the Python dependencies above.

```powershell
python -m pip install "psycopg[binary]==3.3.11"
python -c "from scripts.demo import make_data, Path; make_data(Path.cwd())"
python scripts/run_reconciliation_pipeline.py --nse-input valid.csv --yahoo-input other_staged.csv
python scripts/load_warehouse.py
python scripts/load_warehouse.py
psql -c "SELECT * FROM reconciliation.daily_quality ORDER BY trading_date"
```

The first load inserts 100 observations and replay inserts zero. The loader checks four report hashes and commits one transaction. Identical batches are deduplicated by lineage and ordered detail rows. An unseen correction appends a version. The current view selects the highest batch ID per key. Load corrections serially in authoritative order. Old unseen data can supersede a newer price if loaded out of order. Missing keys do not delete prior observations. Reinstating an earlier identical batch requires an explicit revision policy. JSONB preserves source evidence at the cost of storage and whole-batch memory. For SQL rollback tests, run `psql -v ON_ERROR_STOP=1 -f sql/warehouse.sql -f sql/test_warehouse.sql` against an empty test database.

### Benchmark

`python scripts/benchmark.py --runs 3` measures subprocess startup, CSV reads, both gates, reconciliation, report validation and publication. Fixture setup and unit tests are excluded. Every output key and label is checked. On Linux with Python 3.12.16 and pandas 2.2.3, three 100-key runs took 4.5897, 3.7474 and 3.8943 seconds. The median was 3.8943 seconds. The timing includes interpreter startup. Measure larger windows before choosing another execution engine.

## Operational checks without credentials

```powershell
python scripts/load_bhavcopy_data.py --start-date 2026-02-02 --end-date 2026-02-03 --dry-run
python scripts/upload_validated_to_s3.py --dry-run --limit 5
python scripts/upload_validated_to_s3.py --dry-run --revision --limit 5
```

Downloads use inclusive bounds, local raw files and the full report endpoint for the DATE1 schema. Use repeated --exclude dates for known exchange closures. Other missing dates fail the run. The default skips existing nonempty files. --refresh archives previous bytes before replacement. Always run validation after acquisition. No automated market calendar is assumed.

Live uploads require NSE_S3_BUCKET and a local profile selected by AWS_PROFILE (default project1-s3). Review costs and prefix permissions before using a real account. A dry run never initializes an AWS client. The optional --after cursor is an exact filename in a stable lexicographic listing. Advance only after success. Restart the scan when backfilling earlier files. --revision writes under validated/nse_revisions with date partitions and a SHA-256 directory. It leaves the original object intact. Publication uses conditional writes. Failed uploads return nonzero so the same batch can be retried. The archive has no automatic promotion to a current price.

## Historical baseline

🚧 **Work in progress** - The controlled pandas reconciliation V1 is complete. Scaling, warehouse modelling, orchestration, and production deployment remain future phases.

This project builds a validation-first market-data pipeline for Indian equity data. It ingests, validates, stages, quality-checks, and reconciles official NSE Bhavcopy data against independently delivered Yahoo Finance data downloaded through yfinance.

NSE Bhavcopy is the authoritative primary source for Project 1 V1. yfinance is the initial untrusted secondary source for same-security, same-date OHLCV reconciliation.

BSE Bhavcopy remains a possible V2 extension for cross-exchange price and liquidity analysis.

The project focuses on data-engineering correctness rather than dashboards. Its main concerns are source validation, quarantine handling, idempotent uploads, cloud staging, schema normalization, reusable quality gates, explicit reconciliation rules, failure reporting, traceability, point-in-time correctness, configurable pipeline inputs, and protection against stale-output validation.

## What This Project Demonstrates

- Validation-first ingestion of real financial data
- Handling unreliable exchange-archive behaviour
- Detection of structurally and semantically invalid market-data files
- Separation of raw, validated, quarantine, and staged data zones
- Date-partitioned object storage on Amazon S3
- Least-privilege AWS access for upload scripts
- Idempotent S3 upload behaviour
- Command-line configurable scripts using `argparse`
- Chronological and date-range-based local staging
- Reusable staged-data quality gates
- Explicit NSE-to-Yahoo symbol mapping
- Sequential secondary-source ingestion
- Retry, request-delay, empty-result, and failure-report handling
- Flattening and normalization of yfinance MultiIndex data
- Symbol-to-ticker mapping validation
- Exact cross-source trading-date coverage checks
- Full outer reconciliation on a validated one-to-one business key
- Tolerance-based OHLC comparison
- Exact integer volume comparison
- Explicit matched, mismatched, and missing-record classifications
- Detailed, overall, per-symbol, and per-field reconciliation reports
- Independent validation of generated reconciliation outputs
- Manifest-based validation of the exact reports generated by the current run
- Configurable NSE and Yahoo staged inputs in the local pipeline runner
- Protection against stale-report false passes
- Synthetic automated tests for positive and negative scenarios
- Fail-fast local pipeline execution through non-zero exit codes
- Documentation of data-quality findings and engineering decisions

## Current Project State

Project 1 currently has:

- a working local NSE Bhavcopy validation workflow;
- separate raw, validated, quarantine, and staged data zones;
- controlled and idempotent S3 upload;
- chronological NSE staging and normalization;
- configurable NSE `SERIES` filtering;
- inclusive NSE date-range selection;
- a reusable staged NSE quality gate;
- an explicit ten-symbol NSE-to-Yahoo mapping;
- reusable multi-symbol yfinance ingestion;
- controlled Yahoo retries and request delays;
- normalized Yahoo staged output;
- a separate failed-symbol report;
- a reusable staged Yahoo quality gate;
- completed tolerance-based NSE-versus-Yahoo reconciliation;
- a full outer join on `nse_symbol + trading_date`;
- preserved NSE and Yahoo source values;
- explicit matched, mismatched, and missing-record classifications;
- detailed, overall, per-symbol, and per-field reports;
- an independent reconciliation quality gate;
- manifest-based validation of the exact reports produced by the current run;
- configurable staged NSE and Yahoo inputs in the local runner;
- 24 automated reconciliation tests;
- a five-stage local end-to-end pipeline runner.

The controlled reconciliation prototype currently covers:

```text
NSE symbols:             10
Trading dates:           21
Joined symbol-date rows: 210
Matched rows:            210
Price mismatches:        0
Volume mismatches:       0
Combined mismatches:     0
Missing in NSE:          0
Missing in Yahoo:        0
Overall match rate:      100.00%
Automated tests:         24 passed
Quality-gate result:     PASS
End-to-end runner:       PASS
```

This is a completed pandas reconciliation V1 for the controlled ten-symbol sample.

It is not yet a full-market production pipeline. Scaling, distributed processing, warehouse modelling, scheduling, CI, and deployment remain later phases.

## Local Data Zones

```text
raw/          -> downloaded source files
validated/    -> files that passed validation
quarantine/   -> files rejected by validation
staged/       -> generated cleaned, normalized, and reconciled datasets
```

Current local NSE file counts:

```text
raw/          = 1234 files
validated/    = 1234 files
quarantine/   = 586 files
```

The `validated/` and `staged/` folders are ignored by Git because they contain generated or data-heavy outputs.

Generated reconciliation reports are written under:

```text
staged/reconciliation/
```

The local runner also writes the exact report paths generated by the current reconciliation run to:

```text
staged/reconciliation/latest_report_manifest.json
```

The manifest is generated locally and remains ignored by Git because it is stored under `staged/`.

Python-generated bytecode and cache directories are also ignored:

```text
__pycache__/
*.py[cod]
```

## Current Architecture

```text
NSE Bhavcopy download
        |
        v
raw/
        |
        v
validation gates
        |------------------------------> quarantine/
        |
        v
validated/
        |------------------------------> controlled idempotent S3 upload
        |                                           |
        |                                           v
        |                                S3 validated/nse_bhavcopy/
        |
        v
NSE staging and normalization
        |
        v
staged/nse_bhavcopy/
        |
        v
staged NSE quality gate
        |
        v
authoritative NSE reconciliation input
        |
        +---------------------------------------------+
                                                      |
                                                      v
                                            full outer reconciliation
                                                      ^
                                                      |
        +---------------------------------------------+
        |
config/yfinance_symbol_map.csv
        |
        v
multi-symbol yfinance ingestion
        |------------------------------> failed-symbol report
        |
        v
MultiIndex flattening and normalization
        |
        v
staged/yfinance/
        |
        v
staged Yahoo quality gate
        |
        v
validated Yahoo reconciliation input
        |
        v
full outer join on nse_symbol + trading_date
        |
        v
tolerance-based OHLC comparison
and exact volume comparison
        |
        v
record classification
        |
        +--> matched
        +--> price_mismatch
        +--> volume_mismatch
        +--> price_and_volume_mismatch
        +--> missing_in_nse
        +--> missing_in_yahoo
        |
        v
staged/reconciliation/
        |
        +--> detailed report
        +--> overall summary
        +--> per-symbol summary
        +--> per-field summary
        |
        v
latest_report_manifest.json
        |
        v
independent reconciliation quality gate
        |
        v
24 automated reconciliation tests
        |
        v
local end-to-end pipeline result
```

The local pipeline runner executes the final controlled workflow in this order:

```text
1. staged NSE quality gate
2. staged Yahoo quality gate
3. reconciliation generation
4. reconciliation quality gate
5. automated tests
```

The runner stops immediately when a stage returns a non-zero exit code.

The runner accepts configurable staged NSE and Yahoo inputs. During reconciliation, Stage 3 writes the generated paths to a pending manifest. Stage 4 reads this manifest so that it validates the reports produced by the current run instead of accidentally checking stale reports from an earlier date window.

## Validation Workflow

Validation is handled by:

```text
scripts/validate_bhavcopy.py
```

Current validation gates include:

- file-size sanity checks;
- HTML and error-page detection;
- expected-header validation;
- NSE CSV column-name normalization;
- filename-date parsing;
- filename date versus internal `DATE1` consistency checks;
- required-field validation;
- routing failed files to quarantine.

Files that pass validation are copied into:

```text
validated/
```

Files that fail validation are moved into:

```text
quarantine/
```

This prevents downstream processing from consuming files that appear valid on disk but contain stale, incorrectly dated, HTML, or otherwise invalid content.

## Data-Quality Findings

Documented findings include:

- the NSE archive can return HTML or error content saved with a `.csv` extension;
- stale market data can appear under an incorrect filename or date;
- NSE CSV headers and values may contain leading whitespace;
- some fields use `-` as a missing or not-applicable sentinel;
- `SERIES` contains many instrument categories beyond ordinary equities;
- weekday logic alone cannot identify valid trading days because special Saturday sessions can occur;
- filename dates must be verified against the internal `DATE1` value;
- third-party market-data sources can return rate-limit errors;
- empty DataFrames must not be silently treated as successful downloads;
- yfinance returns ticker data using pandas MultiIndex columns;
- adjusted and unadjusted closing prices must be handled explicitly;
- symbol-to-ticker relationships must be validated against an external mapping contract;
- clean-looking secondary-source data still requires a reusable quality gate;
- output reports must be independently validated rather than trusted because the producer completed successfully;
- a quality gate can falsely pass when it validates old hard-coded reports instead of outputs from the current run;
- generated report paths should therefore be passed explicitly between pipeline stages.

Detailed findings are maintained in:

```text
docs/data_quality_findings.md
docs/problems_log.md
```

## Engineering Decisions

Architecture Decision Records are maintained in:

```text
docs/decisions.md
```

Current major decisions include:

- NSE Bhavcopy is the authoritative primary source.
- NSE archive output is treated as untrusted until it passes validation.
- Raw, validated, quarantine, and staged zones remain separate.
- Validated files are uploaded to S3 using date-partitioned prefixes.
- Upload scripts must be idempotent.
- Project scripts must not use root or administrator AWS credentials.
- Generated staged outputs are not committed to Git.
- Python-generated bytecode is not committed to Git.
- yfinance is the initial secondary source for Project 1 V1.
- yfinance data is treated as an untrusted secondary source.
- Raw Yahoo `Close`, not `Adj Close`, is compared with NSE `CLOSE_PRICE`.
- Yahoo download failures are recorded rather than silently discarded.
- yfinance downloads are processed sequentially to reduce rate-limit risk.
- Staged Yahoo data must pass a reusable quality gate before reconciliation.
- Reconciliation uses a full outer one-to-one join.
- NSE remains authoritative and Yahoo values never overwrite NSE values.
- OHLC fields use absolute-or-relative tolerance matching.
- Volume requires exact integer equality in V1.
- Missing-source records remain explicit.
- Generated reports must pass an independent reconciliation quality gate.
- The quality gate must validate the exact reports produced by the current run.
- Stage 3 writes generated report paths to a JSON manifest.
- Stage 4 reads the same manifest instead of relying on fixed report filenames.
- A previous manifest is removed before a new pipeline run begins.
- Serious failures must return a non-zero process exit code.
- BSE Bhavcopy remains a possible V2 cross-exchange extension.
- Alpha Vantage remains an optional future API-ingestion extension.

## Repository Structure

```text
project1-market-data-reconciliation/
|-- config/
|   `-- yfinance_symbol_map.csv
|-- docs/
|   |-- data_quality_findings.md
|   |-- decisions.md
|   `-- problems_log.md
|-- raw/
|-- validated/                      # generated/data folder, ignored by Git
|-- quarantine/
|-- staged/                         # generated locally, ignored by Git
|   |-- nse_bhavcopy/
|   |-- yfinance/
|   `-- reconciliation/
|       |-- generated report CSV files
|       `-- latest_report_manifest.json
|-- scripts/
|   |-- load_bhavcopy_data.py
|   |-- validate_bhavcopy.py
|   |-- upload_validated_to_s3.py
|   |-- stage_nse_bhavcopy.py
|   |-- check_staged_nse_quality.py
|   |-- download_yfinance_data.py
|   |-- check_staged_yfinance_quality.py
|   |-- reconcile_nse_yfinance.py
|   |-- check_reconciliation_quality.py
|   `-- run_reconciliation_pipeline.py
|-- tests/
|   `-- test_reconciliation_logic.py
|-- .gitignore
|-- requirements.txt
`-- README.md
```

## Cloud Staging

S3 bucket:

```text
project1-market-data-reconciliation-abeer-20260527
```

Validated NSE files are uploaded using date-partitioned prefixes:

```text
validated/nse_bhavcopy/year=YYYY/month=MM/day=DD/<filename>
```

Example:

```text
validated/nse_bhavcopy/year=2022/month=04/day=01/cm01Apr2022bhav.csv
```

The upload script is:

```text
scripts/upload_validated_to_s3.py
```

It:

- reads files only from `validated/`;
- uses AWS CLI profile `project1-s3`;
- uses a limited IAM user rather than root or administrator credentials;
- extracts the trading date from the Bhavcopy filename;
- builds date-partitioned S3 object keys;
- checks whether an object already exists;
- skips existing objects to preserve idempotency;
- uses a controlled default limit of 50 files;
- supports overriding the limit through `--limit`.

## Project Status

### Completed

- [x] Project pivoted to finance-focused market-data reconciliation
- [x] NSE Bhavcopy local ingestion and historical backfill completed
- [x] Data-quality findings documented
- [x] Validation workflow implemented
- [x] Invalid files routed to `quarantine/`
- [x] Valid files copied to `validated/`
- [x] Generated validated and staged outputs excluded from Git
- [x] Python-generated bytecode excluded from Git
- [x] S3 bucket created for cloud staging
- [x] Least-privilege IAM policy created
- [x] Limited S3 uploader IAM user created
- [x] AWS CLI profile `project1-s3` configured
- [x] One-file S3 upload tested
- [x] Controlled 5-file batch upload tested
- [x] Controlled 20-file batch upload tested
- [x] Controlled 50-file batch upload tested
- [x] Upload idempotency verified
- [x] Command-line upload limit added
- [x] Local NSE staging script created
- [x] EQ-series staged output tested
- [x] ALL-series staged output tested
- [x] Staged NSE data-quality-check script created
- [x] 100-file EQ sample quality checked
- [x] Duplicate NSE symbol-date checks passed
- [x] NSE OHLC sanity checks passed
- [x] NSE volume sanity checks passed
- [x] Chronological NSE file sorting implemented
- [x] Inclusive NSE date-range selection implemented
- [x] Contiguous 21-trading-day NSE sample produced
- [x] yfinance selected as the V1 secondary source
- [x] yfinance added to project dependencies
- [x] One-symbol `RELIANCE.NS` smoke test completed
- [x] Yahoo MultiIndex schema and rate-limit behaviour documented
- [x] Initial ten NSE reconciliation symbols selected
- [x] Explicit NSE-to-Yahoo symbol-mapping file created
- [x] Symbol-mapping file validated
- [x] Reusable multi-symbol yfinance ingestion script created
- [x] Sequential Yahoo downloading implemented
- [x] Controlled retries and request delays implemented
- [x] Empty-result detection implemented
- [x] Failed-symbol reporting implemented
- [x] yfinance MultiIndex flattening implemented
- [x] yfinance data normalized into a stable staged schema
- [x] One-symbol yfinance ingestion tested
- [x] Three-symbol yfinance ingestion tested
- [x] Ten-symbol yfinance ingestion tested
- [x] Ten-symbol Yahoo sample validated for schema and null values
- [x] Ten-symbol Yahoo duplicate symbol-date check passed
- [x] Ten-symbol Yahoo OHLC checks passed
- [x] Ten-symbol Yahoo volume checks passed
- [x] Exact NSE-versus-Yahoo trading-date coverage verified
- [x] Reusable yfinance staged-data quality-check script created
- [x] Yahoo schema-contract validation implemented
- [x] Yahoo mapping-consistency validation implemented
- [x] Yahoo per-symbol date-coverage validation implemented
- [x] Yahoo failed-download report validation implemented
- [x] Full ten-symbol yfinance quality gate passed
- [x] Actual cross-source OHLC differences measured before choosing tolerances
- [x] Absolute and relative OHLC tolerance policy defined
- [x] Exact integer volume-comparison policy defined
- [x] Full outer one-to-one reconciliation implemented
- [x] NSE authority and non-overwrite policy implemented
- [x] Detailed reconciliation report implemented
- [x] Overall reconciliation summary implemented
- [x] Per-symbol reconciliation summary implemented
- [x] Per-field reconciliation summary implemented
- [x] Matched-record classification implemented
- [x] Price-mismatch classification implemented
- [x] Volume-mismatch classification implemented
- [x] Combined price-and-volume classification implemented
- [x] Missing-in-NSE classification implemented
- [x] Missing-in-Yahoo classification implemented
- [x] Controlled 210-row reconciliation completed
- [x] Reconciliation result independently inspected
- [x] Reusable reconciliation quality gate implemented
- [x] Reconciliation schemas independently validated
- [x] Reconciliation calculations independently recalculated
- [x] Reconciliation summaries independently validated
- [x] 24 automated reconciliation tests implemented
- [x] Positive and negative test scenarios passed
- [x] Five-stage local pipeline runner implemented
- [x] Staged NSE input made configurable in the local runner
- [x] Staged Yahoo input made configurable in the local runner
- [x] Selected input files validated before pipeline execution
- [x] Exact generated reconciliation paths written to a JSON manifest
- [x] Reconciliation quality gate connected to the generated manifest
- [x] Stale-report false-pass risk removed from the local runner
- [x] Missing manifest produces a non-zero failure exit code
- [x] End-to-end reconciliation pipeline passed

### In Progress or Planned

- [ ] Scale reconciliation beyond the controlled ten-symbol universe
- [ ] Test additional date windows and market conditions
- [ ] Investigate legitimate provider differences at larger scale
- [ ] Add corporate-action-aware comparison rules
- [ ] Add automated tests for earlier ingestion and staging modules
- [ ] Add continuous integration checks
- [ ] Add PySpark reconciliation for larger datasets
- [ ] Add dbt dimensional models
- [ ] Build an SCD2 instrument master
- [ ] Add Airflow orchestration
- [ ] Add Snowflake destination and analytical queries
- [ ] Add Docker packaging
- [ ] Optionally add BSE cross-exchange comparison in V2

## Tech Stack

### Current

- Python
- pandas
- `unittest`
- yfinance
- boto3
- Amazon S3
- AWS IAM
- Git
- GitHub

### Planned

- PySpark
- dbt
- Snowflake
- Airflow
- Docker
- GitHub Actions

## Setup

Install project dependencies:

```powershell
python -m pip install -r requirements.txt
```

Current direct dependencies:

```text
pandas
boto3
yfinance
```

## Run NSE Validation

```powershell
python scripts\validate_bhavcopy.py
```

Expected behaviour:

```text
valid files   -> copied to validated/
invalid files -> moved to quarantine/
```

## Stage Validated NSE Bhavcopy Files

The NSE staging script is:

```text
scripts/stage_nse_bhavcopy.py
```

It reads validated NSE Bhavcopy files and produces a cleaned local staged dataset.

The script:

- strips whitespace from column names;
- strips whitespace from string values;
- converts NSE sentinel value `-` into null;
- converts price, quantity, turnover, delivery, and trade-count columns to numeric types;
- adds `trading_date`;
- adds `source_file`;
- adds `source`;
- supports filtering by NSE `SERIES`;
- supports controlled file limits;
- extracts trading dates from filenames;
- sorts files chronologically;
- supports inclusive start and end dates;
- creates date-aware output filenames.

### Default staging behaviour

```powershell
python scripts\stage_nse_bhavcopy.py
```

When no date range or explicit file limit is supplied, the script stages the first five files in chronological order and keeps only `EQ` rows.

### File-limit examples

```powershell
python scripts\stage_nse_bhavcopy.py --limit 10
python scripts\stage_nse_bhavcopy.py --limit 2 --series ALL
python scripts\stage_nse_bhavcopy.py --limit 5 --series BE
```

### Stage a specific trading-date range

```powershell
python scripts\stage_nse_bhavcopy.py `
    --start-date 2026-03-01 `
    --end-date 2026-04-02 `
    --series EQ
```

The NSE staging date boundaries are inclusive.

When a date range is supplied without `--limit`, every validated file matching the requested range is processed.

Date filtering occurs before an optional file limit is applied.

Example with a date range and limit:

```powershell
python scripts\stage_nse_bhavcopy.py `
    --start-date 2026-03-01 `
    --end-date 2026-04-02 `
    --series EQ `
    --limit 10
```

This selects the first ten matching files after they have been chronologically sorted and filtered to the requested range.

### Current contiguous NSE reconciliation sample

Command:

```powershell
python scripts\stage_nse_bhavcopy.py `
    --start-date 2026-03-01 `
    --end-date 2026-04-02 `
    --series EQ
```

Result:

```text
Requested date range: 2026-03-01 to 2026-04-02
Actual trading-date range: 2026-03-02 to 2026-04-02
Files staged: 21
Rows before EQ filter: 66368
Rows after EQ filter: 51143
Unique trading dates: 21
Unique symbols: 2474
Null values: 0
Duplicate symbol-date rows: 0
OHLC violations: 0
Rows with TTL_TRD_QNTY <= 0: 0
```

Generated file:

```text
staged/nse_bhavcopy/nse_bhavcopy_eq_2026-03-01_to_2026-04-02_staged.csv
```

The requested range starts on March 1, but the first available validated trading file is March 2. The staging script reports both the requested boundaries and the actual available trading-date range.

Generated staged outputs are written under:

```text
staged/nse_bhavcopy/
```

The `staged/` folder is ignored by Git.

## Check Staged NSE Data Quality

The default quality-check command is:

```powershell
python scripts\check_staged_nse_quality.py
```

To check a specific staged file:

```powershell
python scripts\check_staged_nse_quality.py `
    --input "staged\nse_bhavcopy\nse_bhavcopy_eq_2026-03-01_to_2026-04-02_staged.csv"
```

The quality-check script verifies:

- row and column counts;
- date range;
- unique trading dates;
- unique symbols;
- `SERIES` distribution;
- null values;
- duplicate `trading_date` and `SYMBOL` combinations;
- invalid OHLC relationships;
- zero or negative traded quantities.

### Current 100-file EQ quality-check result

```text
Rows: 188743
Columns: 18
Date range: 2021-06-01 to 2026-04-02
Unique trading dates: 100
Unique symbols: 2925
Duplicate symbol-date rows: 0
HIGH_PRICE < LOW_PRICE rows: 0
OPEN_PRICE outside HIGH/LOW rows: 0
CLOSE_PRICE outside HIGH/LOW rows: 0
Rows with TTL_TRD_QNTY <= 0: 0
```

### Current contiguous 21-day EQ quality-check result

```text
Rows: 51143
Columns: 18
Date range: 2026-03-02 to 2026-04-02
Unique trading dates: 21
Unique symbols: 2474
Null values: 0
Duplicate symbol-date rows: 0
HIGH_PRICE < LOW_PRICE rows: 0
OPEN_PRICE outside HIGH/LOW rows: 0
CLOSE_PRICE outside HIGH/LOW rows: 0
Rows with TTL_TRD_QNTY <= 0: 0
```

These results confirm that the staged NSE dataset is suitable as the authoritative input for the controlled reconciliation prototype.

## yfinance Secondary Source

yfinance was selected as the initial secondary source for Project 1 V1.

The explicit NSE-to-Yahoo symbol mapping is stored in:

```text
config/yfinance_symbol_map.csv
```

The current mappings are:

```text
RELIANCE   -> RELIANCE.NS
HDFCBANK   -> HDFCBANK.NS
ICICIBANK  -> ICICIBANK.NS
SBIN       -> SBIN.NS
TCS        -> TCS.NS
INFY       -> INFY.NS
ITC        -> ITC.NS
TATASTEEL  -> TATASTEEL.NS
ONGC       -> ONGC.NS
ASHOKLEY   -> ASHOKLEY.NS
```

These symbols were selected because:

- each appears on all 21 NSE trading dates in the reconciliation window;
- each has valid close-price and volume data;
- they represent multiple industries and price ranges;
- each has a clear Yahoo `.NS` mapping;
- the sample avoids relying only on extremely high-volume speculative securities or exchange-traded products.

### Initial smoke test

The first smoke test used:

```text
Ticker:      RELIANCE.NS
Start:       2026-03-01
End:         2026-04-03
Interval:    daily
auto_adjust: False
```

The yfinance end date is exclusive. Therefore, `2026-04-03` was used to retrieve data through `2026-04-02`.

Smoke-test result:

```text
Rows returned:       21
First returned date: 2026-03-02
Last returned date:  2026-04-02
Index type:          DatetimeIndex
Column type:         MultiIndex
Null values:         0
```

Returned fields:

```text
Adj Close
Close
High
Low
Open
Volume
```

Important findings:

- yfinance returns ticker data using a two-level pandas `MultiIndex`;
- the ingestion script must flatten and normalize these columns;
- `Close` and `Adj Close` are both returned when `auto_adjust=False`;
- NSE `CLOSE_PRICE` is compared with Yahoo raw `Close`;
- `Adj Close` is retained only as supplementary information;
- floating-point differences require tolerance-based comparisons;
- empty DataFrames must not be silently treated as successful downloads;
- external-source rate limits and failures must be recorded explicitly.

## Reusable Multi-Symbol yfinance Ingestion

The reusable downloader is:

```text
scripts/download_yfinance_data.py
```

The downloader:

- reads the NSE-to-Yahoo symbol-mapping CSV;
- validates required mapping columns;
- rejects blank or missing mappings;
- rejects duplicate NSE symbols;
- rejects duplicate Yahoo tickers;
- verifies that Yahoo tickers end in `.NS`;
- accepts an inclusive `--start-date`;
- accepts an exclusive `--end-date`;
- supports controlled symbol selection with `--limit`;
- downloads symbols sequentially;
- waits between symbols to reduce rate-limit risk;
- performs controlled retries;
- rejects empty DataFrames;
- flattens yfinance MultiIndex columns;
- normalizes Yahoo data into a stable staged schema;
- preserves raw `Close` and `Adj Close` separately;
- converts prices and volume into numeric types;
- records NSE symbol, Yahoo ticker, and source metadata;
- writes all successful rows into one staged CSV;
- writes failed symbols into a separate failure report.

### Command-line options

View the available options:

```powershell
python scripts\download_yfinance_data.py --help
```

Important options include:

```text
--mapping
--start-date
--end-date
--limit
--max-attempts
--retry-delay
--request-delay
```

### One-symbol test

```powershell
python scripts\download_yfinance_data.py `
    --start-date 2026-03-01 `
    --end-date 2026-04-03 `
    --limit 1
```

Result:

```text
Successful symbols: 1
Failed symbols:     0
Rows:               21
Date range:         2026-03-02 to 2026-04-02
```

### Three-symbol test

```powershell
python scripts\download_yfinance_data.py `
    --start-date 2026-03-01 `
    --end-date 2026-04-03 `
    --limit 3
```

Result:

```text
Successful symbols: 3
Failed symbols:     0
Rows:               63
Date range:         2026-03-02 to 2026-04-02
```

### Complete ten-symbol test

```powershell
python scripts\download_yfinance_data.py `
    --start-date 2026-03-01 `
    --end-date 2026-04-03
```

Result:

```text
Symbols selected:      10
Successful symbols:    10
Failed symbols:        0
Rows:                  210
Unique trading dates:  21
Date range:            2026-03-02 to 2026-04-02
```

### Normalized yfinance staged schema

```text
trading_date
nse_symbol
yahoo_ticker
open_price
high_price
low_price
close_price
adjusted_close
volume
source
```

### Generated yfinance outputs

```text
staged/yfinance/yfinance_2026-03-01_to_2026-04-02_staged.csv
staged/yfinance/yfinance_2026-03-01_to_2026-04-02_failures.csv
```

The failure report is created even when no failures occur. This gives downstream automation a predictable output structure.

### Full ten-symbol ingestion validation result

```text
Expected schema matched: yes
Rows: 210
Columns: 10
Unique NSE symbols: 10
Unique Yahoo tickers: 10
Unique trading dates: 21
Date range: 2026-03-02 to 2026-04-02
Null values: 0
Duplicate symbol-date rows: 0
HIGH below LOW rows: 0
OPEN outside HIGH/LOW rows: 0
CLOSE outside HIGH/LOW rows: 0
Non-positive volume rows: 0
NSE/Yahoo date-coverage failures: 0
Download failures: 0
```

Each of the ten symbols contains exactly 21 rows and 21 distinct trading dates.

The exact NSE and Yahoo date sets match for all selected symbols.

## Check Staged yfinance Data Quality

The reusable yfinance quality-check script is:

```text
scripts/check_staged_yfinance_quality.py
```

It acts as the quality gate between normalized Yahoo ingestion and NSE-versus-Yahoo reconciliation.

The script validates:

- staged-file existence;
- non-empty staged content;
- the expected staged schema and column order;
- valid trading-date values;
- numeric OHLCV fields;
- critical null values;
- duplicate `nse_symbol` and `trading_date` business keys;
- one-to-one NSE-symbol and Yahoo-ticker relationships;
- consistency with `config/yfinance_symbol_map.csv`;
- the expected `YAHOO_FINANCE` source value;
- HIGH-versus-LOW relationships;
- OPEN and CLOSE positions within the HIGH/LOW range;
- positive traded volume;
- per-symbol trading-date coverage;
- failed-download report existence;
- failed-download report schema;
- whether any Yahoo downloads failed.

Run the default quality check:

```powershell
python scripts\check_staged_yfinance_quality.py
```

The default input is:

```text
staged/yfinance/yfinance_2026-03-01_to_2026-04-02_staged.csv
```

The default mapping file is:

```text
config/yfinance_symbol_map.csv
```

The failure-report path is automatically derived from the staged filename:

```text
staged/yfinance/yfinance_2026-03-01_to_2026-04-02_failures.csv
```

A different staged input can be checked using:

```powershell
python scripts\check_staged_yfinance_quality.py `
    --input "staged\yfinance\<staged-file>.csv"
```

A specific mapping file can be supplied using:

```powershell
python scripts\check_staged_yfinance_quality.py `
    --input "staged\yfinance\<staged-file>.csv" `
    --mapping "config\yfinance_symbol_map.csv"
```

A specific failure report can be supplied using:

```powershell
python scripts\check_staged_yfinance_quality.py `
    --input "staged\yfinance\<staged-file>.csv" `
    --failure-report "staged\yfinance\<failure-file>.csv"
```

### Current ten-symbol quality-gate result

```text
Schema matches expected: True
Rows: 210
Columns: 10
Unique NSE symbols: 10
Unique Yahoo tickers: 10
Unique trading dates: 21
Date range: 2026-03-02 to 2026-04-02
Critical null values: 0
Duplicate symbol-date rows: 0
Symbols mapped to multiple tickers: 0
Tickers mapped to multiple symbols: 0
Unmapped staged symbols: 0
Ticker-mapping mismatches: 0
Source values: YAHOO_FINANCE
HIGH below LOW rows: 0
OPEN outside HIGH/LOW rows: 0
CLOSE outside HIGH/LOW rows: 0
Non-positive volume rows: 0
Symbols with incomplete coverage: 0
Failure-report rows: 0
Final result: PASS
```

Each of the ten selected securities contains exactly 21 rows covering the same 21 trading dates.

The quality-check script exits with status code `1` when a serious issue is detected. Future orchestration can use this behaviour to stop the pipeline before invalid Yahoo data enters reconciliation.

`adjusted_close` remains in the staged schema and its null values are reported, but it is not treated as a critical reconciliation field. Raw Yahoo `close_price` remains the comparison field for NSE `CLOSE_PRICE`.

## Upload Validated Files to S3

Run the default controlled upload:

```powershell
python scripts\upload_validated_to_s3.py
```

The default upload limit is:

```python
DEFAULT_MAX_FILES_TO_UPLOAD = 50
```

Override it from the command line:

```powershell
python scripts\upload_validated_to_s3.py --limit 10
```

Invalid limits are rejected:

```powershell
python scripts\upload_validated_to_s3.py --limit 0
```

Rerunning the uploader skips objects that already exist in S3.

## NSE-versus-yfinance Reconciliation

The reconciliation producer is:

```text
scripts/reconcile_nse_yfinance.py
```

Run the default controlled reconciliation:

```powershell
python scripts\reconcile_nse_yfinance.py
```

View its configurable paths and tolerance options:

```powershell
python scripts\reconcile_nse_yfinance.py --help
```

### Configurable reconciliation inputs

The producer accepts configurable paths for:

```text
--nse-input
--yahoo-input
--mapping
--output-dir
--report-manifest
```

A report manifest can be generated by passing:

```powershell
python scripts\reconcile_nse_yfinance.py `
    --report-manifest "staged\reconciliation\latest_report_manifest.json"
```

The manifest contains the exact absolute paths of the four reports produced by that execution:

```json
{
  "detail": "path-to-detail-report.csv",
  "summary": "path-to-summary-report.csv",
  "by_symbol": "path-to-symbol-summary.csv",
  "by_field": "path-to-field-summary.csv"
}
```

### Reconciliation scope

The controlled V1 comparison uses:

```text
Mapped NSE symbols:      10
Trading dates:           21
Expected joined rows:    210
Business key:            nse_symbol + trading_date
Primary authority:       NSE Bhavcopy
Secondary source:        Yahoo Finance
Join type:               full outer
Join relationship:       one-to-one
```

The reconciliation script filters the staged NSE dataset to the mapped ten-symbol universe before joining it with staged Yahoo data.

### Authority and preservation rules

NSE Bhavcopy remains authoritative.

Yahoo values never silently replace NSE values.

The detailed report preserves:

- both source OHLC values;
- both source volume values;
- both source labels;
- the Yahoo ticker;
- the NSE source filename;
- calculated differences;
- match flags;
- tolerance values;
- join status;
- final classification.

### OHLC tolerance policy

For OPEN, HIGH, LOW, and CLOSE, the workflow calculates:

```text
absolute difference
percentage difference using NSE as the reference
field-level match flag
```

A price field is considered matched when either condition passes:

```text
absolute difference <= 0.001 rupees
```

or:

```text
percentage difference <= 0.00001%
```

The conditions use logical OR.

The thresholds were chosen after measuring the actual controlled dataset:

```text
Maximum observed OHLC absolute difference:
approximately 0.000098 rupees

Maximum observed OHLC percentage difference:
approximately 0.000005%
```

The observed values were consistent with floating-point representation or serialization noise rather than meaningful market-price disagreement.

The absolute threshold remains below one paisa and is approximately ten times the largest observed representation difference.

### Volume policy

NSE `TTL_TRD_QNTY` is compared with Yahoo `volume`.

Volume requires exact integer equality in V1.

Observed controlled result:

```text
Exact volume matches: 210 of 210
Volume mismatches:    0
```

No volume tolerance is introduced because the current evidence does not justify one.

### Record classifications

Every output row receives exactly one classification:

```text
matched
price_mismatch
volume_mismatch
price_and_volume_mismatch
missing_in_nse
missing_in_yahoo
```

A full outer join ensures that missing-source rows remain visible instead of being silently discarded.

### Generated reports

The controlled V1 run produces:

```text
staged/reconciliation/nse_yfinance_reconciliation_2026-03-02_to_2026-04-02_detail.csv
staged/reconciliation/nse_yfinance_reconciliation_2026-03-02_to_2026-04-02_summary.csv
staged/reconciliation/nse_yfinance_reconciliation_2026-03-02_to_2026-04-02_by_symbol.csv
staged/reconciliation/nse_yfinance_reconciliation_2026-03-02_to_2026-04-02_by_field.csv
```

The detailed report contains 39 columns.

Generated reconciliation reports remain ignored by Git because they are reproducible pipeline outputs.

### Verified reconciliation result

```text
Joined rows:                     210
Unique symbols:                 10
Unique trading dates:           21
Matched rows:                   210
Price mismatches:               0
Volume mismatches:              0
Price-and-volume mismatches:    0
Missing in NSE:                 0
Missing in Yahoo:               0
Overall match rate:             100.00%
Duplicate business keys:        0
Null classifications:           0
```

## Check Reconciliation Quality

The independent reconciliation quality gate is:

```text
scripts/check_reconciliation_quality.py
```

Run it using the default controlled outputs:

```powershell
python scripts\check_reconciliation_quality.py
```

View configurable report paths and validation options:

```powershell
python scripts\check_reconciliation_quality.py --help
```

The quality gate independently validates:

- report-file existence;
- non-empty reports;
- exact schema and column ordering;
- valid business keys;
- duplicate-key absence;
- mapping consistency;
- NSE and Yahoo source contracts;
- tolerance values;
- absolute-difference calculations;
- percentage-difference calculations;
- OHLC match flags;
- exact volume comparison;
- join statuses;
- final classifications;
- overall-summary consistency;
- per-symbol-summary consistency;
- per-field-summary consistency.

The quality gate does not assume that the reconciliation producer is correct merely because it completed successfully.

It independently recalculates critical values and exits with status code `1` when a serious inconsistency is detected.

### Validate reports through a manifest

The checker can read the exact generated report paths from a JSON manifest:

```powershell
python scripts\check_reconciliation_quality.py `
    --report-manifest "staged\reconciliation\latest_report_manifest.json"
```

When `--report-manifest` is supplied, the manifest paths override the default individual report paths.

The manifest must:

- exist;
- be a valid JSON object;
- contain `detail`;
- contain `summary`;
- contain `by_symbol`;
- contain `by_field`;
- provide a non-empty string path for every required report.

A missing manifest causes the checker to fail with exit code `1` rather than silently falling back to old default reports.

Verified negative result:

```text
RESULT: FAIL — Report manifest does not exist: <requested-path>
Exit code: 1
```

Verified successful result:

```text
Reconciliation quality gate: PASS
```

## Automated Reconciliation Tests

Automated tests are stored in:

```text
tests/test_reconciliation_logic.py
```

Run the full test suite:

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

The 24 automated reconciliation tests cover:

- exact matches;
- floating-point differences within absolute tolerance;
- relative-tolerance matches;
- price mismatches;
- volume mismatches;
- combined price-and-volume mismatches;
- missing NSE records;
- missing Yahoo records;
- duplicate NSE business keys;
- duplicate Yahoo business keys;
- zero-reference percentage calculations;
- negative tolerance rejection;
- valid reconciliation quality-gate behaviour;
- mapping violations;
- source-contract violations;
- tampered difference calculations;
- tampered classifications;
- inconsistent summary reports;
- valid report-manifest loading;
- missing report-manifest rejection;
- malformed JSON manifest rejection;
- missing required manifest-key rejection;
- empty manifest-path rejection;
- manifest references to missing report files.

Verified result:

```text
Tests run: 24
Tests passed: 24
Failures: 0
Errors: 0
```

## Run the End-to-End Reconciliation Pipeline

The local pipeline runner is:

```text
scripts/run_reconciliation_pipeline.py
```

It is a lightweight local orchestration layer and a precursor to future CI or Airflow scheduling.

Run the complete controlled pipeline:

```powershell
python scripts\run_reconciliation_pipeline.py
```

The runner executes:

```text
1. scripts/check_staged_nse_quality.py
2. scripts/check_staged_yfinance_quality.py
3. scripts/reconcile_nse_yfinance.py
4. scripts/check_reconciliation_quality.py
5. python -m unittest discover -s tests -p "test_*.py" -v
```

The runner uses the current Python interpreter, executes from the project root, reports stage timings, and stops immediately when any stage returns a non-zero exit code.

Before the data stages begin, the runner:

- resolves relative NSE and Yahoo paths against the project root;
- verifies that the selected NSE staged input exists;
- verifies that the selected Yahoo staged input exists;
- fails before Stage 1 when either selected input is missing;
- removes any previous report manifest;
- uses the current Python interpreter for every subprocess;
- executes every stage from the project root.

During the run:

- Stage 1 validates the selected NSE staged file;
- Stage 2 validates the selected Yahoo staged file;
- Stage 3 reconciles those same selected files;
- Stage 3 writes the four report paths to a pending manifest;
- Stage 4 reads that same manifest;
- Stage 4 validates the exact outputs generated during Stage 3;
- Stage 5 runs the reconciliation and staged NSE tests unless `--skip-tests` is supplied.

This prevents the reconciliation quality gate from accidentally validating fixed or stale reports from a previous date window.

The manifest is generated under `staged/` and is ignored by Git.

### Run without automated tests

```powershell
python scripts\run_reconciliation_pipeline.py --skip-tests
```

### Run with different staged NSE and Yahoo inputs

```powershell
python scripts\run_reconciliation_pipeline.py `
    --nse-input "staged\nse_bhavcopy\<staged-nse-file>.csv" `
    --yahoo-input "staged\yfinance\<staged-yahoo-file>.csv"
```

### Available runner options

```text
--nse-input
--yahoo-input
--skip-tests
```

### Fail-fast behaviour

An invalid Yahoo input fails before any pipeline stage begins:

```text
Staged Yahoo Finance input not found: <requested-path>
```

A missing report manifest causes the reconciliation quality gate to fail rather than revert to default report filenames.

Any failed subprocess returns a non-zero exit code, stops the remaining stages, and causes the pipeline result to fail.

### Verified end-to-end result

```text
Staged NSE quality gate:          PASS
Staged Yahoo quality gate:        PASS
Reconciliation generation:        PASS
Reconciliation quality gate:      PASS
Automated tests:                  24 of 24 passed
Total pipeline time:              approximately 5.14 seconds
Final pipeline result:            PASS
```

Controlled reconciliation result:

```text
Joined rows:                      210
Matched rows:                     210
Price mismatches:                 0
Volume mismatches:                0
Price-and-volume mismatches:      0
Missing in NSE:                   0
Missing in Yahoo:                 0
Overall match rate:               100.00%
```

## What This Project Does Not Yet Do

The project does not yet:

- reconcile the complete NSE equity universe;
- validate tolerance behaviour across substantially larger date windows;
- implement corporate-action-aware comparison rules;
- ingest BSE Bhavcopy;
- ingest Alpha Vantage as an additional source;
- build a dimensional warehouse schema;
- build an SCD2 instrument master;
- include PySpark reconciliation;
- include Airflow orchestration;
- include dbt models;
- include Snowflake analytical tables;
- include Docker packaging;
- include automated GitHub Actions CI;
- include production deployment or scheduling;
- provide production market-data guarantees.

The current milestone provides:

- reliable NSE ingestion and validation;
- controlled S3 cloud staging;
- clean chronological NSE staging;
- a reusable staged NSE quality gate;
- explicit symbol mapping;
- reusable multi-symbol yfinance ingestion;
- retry and failed-download handling;
- normalized Yahoo staged data;
- exact cross-source date alignment;
- a reusable staged Yahoo quality gate;
- a documented reconciliation contract;
- complete controlled NSE-versus-Yahoo reconciliation;
- independently validated reconciliation outputs;
- configurable staged NSE and Yahoo pipeline inputs;
- manifest-based current-run report validation;
- protection against stale-report false passes;
- 24 automated reconciliation tests;
- a fail-fast local pipeline runner.

## Next Steps

1. Complete a guided line-by-line review of the controlled pandas V1.
2. Explain the complete pipeline and its engineering decisions from memory.
3. Scale reconciliation to a larger controlled symbol universe.
4. Test additional date windows and market conditions.
5. Measure whether price and volume differences remain stable at larger scale.
6. Investigate legitimate provider-specific discrepancies.
7. Add corporate-action-aware comparison rules.
8. Add automated tests for ingestion and staging modules.
9. Add automated tests for manifest generation and manifest validation.
10. Add GitHub Actions for automated checks.
11. Add PySpark for scalable reconciliation.
12. Add dbt models and dimensional warehouse structures.
13. Build an SCD2 instrument master.
14. Add Airflow orchestration.
15. Add Snowflake destination and analytical queries.
16. Add Docker packaging.
17. Optionally add BSE as a V2 cross-exchange extension.
