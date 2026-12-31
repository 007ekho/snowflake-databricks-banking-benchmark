# Benchmark methodology

[Overview](../README.md) · [Evidence and interpretation](technical_findings.md)

The reference run took place on 31 December 2026. Use benchmark ID `b0aabef7-39d3-43a0-9d5b-e152b8963386` to identify the matching raw and statement records. Earlier small-scale experiments serve as diagnostic evidence only.

## Experimental design

The client ran in Manchester. Both platforms ran in AWS eu-west-1 (Ireland). Snowflake ran first, then Databricks. Each platform completed five sequential iterations with a common set of workload definitions. Warehouse labels describe vendor-specific configurations. CPU, memory, physical storage layout and task parallelism were not matched.

| Parameter | Full-scale run | Quick test |
|---|---:|---:|
| History in days | 100 | 100 |
| Transactions per day | 1,000,000 | 1,000 |
| Historical rows | 100,000,000 | 100,000 |
| Accounts generated | 200,000 | 200,000 |
| Accounts active in initial history | 200,000 | 100,000 |
| Corrections / new rows | 100,000 / 900,000 | 100 / 900 |
| Final transaction rows | 100,900,000 | 100,900 |
| Dashboard workers | 10 | 10 |
| Iterations | 5 | 2 |

The quick test checks functionality. Its shorter account histories, smaller MERGE source and different run count prevent isolating the effect of target size.

## Input generation

Snowflake uses GENERATOR and Databricks uses range to create sequential identifiers. Both use the same formulas. Transaction IDs start at zero. The history begins on 1 January 2026.

- Account ID is `MOD(txn_id * 7919, 200000)`. Each full-scale account has five transactions per day before filtering. Activity is more uniform than a typical retail bank's.
- Account identifiers determine branch and account type. The five branches are Manchester, Lagos, Mumbai, São Paulo and Warsaw. Account types are current, savings and business.
- Amounts use `MOD(txn_id * 104729, 999983) / 100` as decimal values with two fractional digits. The incoming dataset adds one monetary unit to all generated amounts, including new rows.
- Every 97th identifier, including zero, is marked failed. Posted salary and incoming transfers count as credits. Card, cash, bill, outgoing transfer and fee entries count as debits. Opening balances start at zero.

## Execution sequence

The runner validates the Snowflake warehouse, builds the two datasets and compares initial counts and gross totals. A preliminary account-count query activates compute. The four measured workloads run in this order on each iteration.

| Workload | Timed statements | Work performed |
|---|---:|---|
| Overnight batch | 2 | Recreate enriched transactions from unchanged history. Group posted transactions by account, branch and day, then calculate running balances. |
| Daily update | 1 | Join incoming rows to accounts and MERGE by transaction ID. Update amount and status for matches and insert new rows. Corrections target 10 April and new rows target 11 April. |
| Balance refresh | 2 | Delete affected account balances from the earliest changed date. Recalculate cumulative balances over posted history before inserting the affected dates. |
| Dashboards | 20 | Each of ten concurrent workers executes a branch/month transaction report followed by the 20 accounts with the lowest historical daily closing balance in its branch. |

Every iteration restores the same logical baseline before MERGE. The refresh is inside the workflow but timed separately. DELETE and INSERT are separate statements. An interrupted refresh can leave incomplete balances until the baseline is rebuilt. Monthly dashboards cover January through March, so those reports do not exercise the April changes. The historical balance report reads the refreshed table.

## Timing and validation

Python uses time.perf_counter() for elapsed duration and UTC timestamps for correlation. The workload timer includes client and connector overhead, result fetching, and thread scheduling for dashboards. The statement timer covers execution and result retrieval. Parallel statements overlap, so adding their times would overstate user wait time. The complete cycle used in commercial modelling sums the four measured workload intervals per iteration and excludes setup, validation and reporting.

Result reuse is disabled through USE_CACHED_RESULT on Snowflake and use_cached_result on Databricks. Data and metadata caches may remain warm. There is no controlled cold-cache phase. Validation queries also touch data between iterations and may affect cache state.

| Check | Passing condition |
|---|---|
| Initial baseline | Both platforms agree on COUNT(*) and SUM(amount). The observed starting values were 100,000,000 and 499,990,989,574.16. |
| Row count | History plus incoming records minus matched corrections gives 100,900,000. |
| Transaction uniqueness | Distinct transaction IDs equal total rows. |
| Freshness | The latest posted date equals the latest recorded balance date after date normalisation. |
| Net reconciliation | The sum of signed posted amounts equals the sum of daily net totals. |
| Running balances | For each recorded account-day, the prior closing balance plus the daily total equals the current closing balance. LAG supplies zero for the first record. Null values fail the check. |
| Cross-platform comparison | Corresponding runs return matching counts, gross totals, dates, net reconciliation values and running-balance violation counts. |

The expected final gross amount is 504,491,939,269.94. Gross transaction amounts include failed records and are distinct from signed posted balances. The code compares gross totals across platforms. It does not independently assert this numerical constant.

A failed validation prevents the reporting stage from starting. Existing outputs from previous runs may remain. Verify IDs before interpreting them. A workload PASS reflects the iteration checks. Missing account-days, offsetting errors in daily totals, report-level discrepancies and identical mistakes on both platforms can escape these checks.

## Infrastructure and pricing

Snowflake uses Enterprise Edition with a STANDARD Gen2 X-Small warehouse, 60-second auto-suspend and auto-resume. The preflight checks type, size, generation and auto-suspend. Databricks uses Premium Serverless SQL 2X-Small with one minimum and one maximum cluster, verified separately through system.compute.warehouses.

| AWS Ireland price input | Units per running hour | USD per unit | USD per running hour |
|---|---:|---:|---:|
| Snowflake Enterprise | 1.35 credits | 3.90 | 5.265 |
| Databricks Premium Serverless SQL | 4 DBUs | 0.91 | 3.64 |

Pricing basis reviewed 31 December 2026. Snowflake's [Service Consumption Table](https://www.snowflake.com/legal-files/CreditConsumptionTable.pdf), Tables 1(b) and 2(a), supplies the AWS Gen2 XS rate and EU Dublin Enterprise on-demand price. The new account's rate sheet had no rows at the time of review. The Databricks list price comes from system.billing.list_prices for PREMIUM_SERVERLESS_SQL_COMPUTE_EUROPE_IRELAND. The [technical findings](technical_findings.md#pricing-and-configuration-checks) describe the independent consumption check.

Estimated cost = client elapsed seconds × hourly list rate ÷ 3,600. Summary costs use unrounded median durations. The model assigns the running rate to client intervals, including client overhead. It excludes idle periods, minimum billing, startup outside measured intervals, validation, setup, storage, transfers, discounts and other charges. A full invoice comparison requires isolated billing data.

## Statistics and reproducibility

- Median is the third ordered observation in five trials. Sample standard deviation uses a denominator of four. Coefficient of variation (CV) is 100 × sample standard deviation ÷ mean.
- Speed advantage is slower time ÷ faster time. Percentage saving is 100 × (higher value − lower value) ÷ higher value.
- Sum paired workload durations within each iteration before calculating a combined median. For repeated-workload scenarios multiply workload means by assumed frequencies, then apply the hourly rate.
- Use the full-precision CSVs for recalculation. The analysis in this documentation uses the printed workload times rounded to hundredths and the supplied statement records. Last-digit differences are possible.
- Five observations in a fixed order do not establish tail latency, statistical significance, independence or SLA guarantees. No ingestion, resilience, streaming, security or regulatory assessment was performed.

## Implementation map

| File | Responsibility |
|---|---|
| `bank_test.py` | Configuration, connection setup, generation, workload scheduling and charts |
| `run_all.py` | Shared benchmark ID, preflight, orchestration and cross-platform checks |
| `validation.py` | Warehouse settings, integrity checks and reconciliation |
| `statement_metrics.py` | Statement duration, timestamps, user and query identifiers |
| `reporting.py` | Export raw observations, statement records and median summaries |

For profiling, match query IDs to [Snowflake query history](https://docs.snowflake.com/en/sql-reference/account-usage/query_history), [Snowflake operator statistics](https://docs.snowflake.com/en/sql-reference/functions/get_query_operator_stats), [Databricks query history](https://docs.databricks.com/aws/en/admin/system-tables/query-history), [query profiles](https://docs.databricks.com/aws/en/sql/user/queries/query-profile) and [Delta history](https://docs.databricks.com/aws/en/delta/history). History may arrive after the client completes. Capture profiles promptly and remove account details, usernames and private URLs before sharing.
