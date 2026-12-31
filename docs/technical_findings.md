# Technical findings and commercial analysis

[Executive summary](../README.md) · [Methodology](methodology.md)

**The decision depends on the business deadline.** Databricks won the transaction MERGE in all five runs. When the bank also needed current balances, Snowflake delivered the lower median time. Databricks had the narrower range. The same distinction matters for cost planning.

The full-scale benchmark ran on AWS Ireland on 31 December 2026. The workload tables below use full-precision CSV durations and round only for display. Operator investigations use selected statements from the same experiment. Earlier diagnostic runs are identified separately.

## Five-run evidence

| Platform | Run | Batch | MERGE | Refresh | Reports | MERGE + refresh | Four workloads |
|---|---:|---:|---:|---:|---:|---:|---:|
| Snowflake | 1 | 21.20 | 15.16 | 7.67 | 3.78 | 22.84 | 47.82 |
| Snowflake | 2 | 20.17 | 16.76 | 7.19 | 4.12 | 23.96 | 48.24 |
| Snowflake | 3 | 19.93 | 30.03 | 7.61 | 3.67 | 37.63 | 61.23 |
| Snowflake | 4 | 20.09 | 24.26 | 8.33 | 3.80 | 32.59 | 56.48 |
| Snowflake | 5 | 20.60 | 14.63 | 8.40 | 3.72 | 23.03 | 47.34 |
| Databricks | 1 | 40.10 | 5.43 | 26.31 | 3.15 | 31.74 | 74.99 |
| Databricks | 2 | 38.90 | 4.43 | 25.93 | 3.09 | 30.37 | 72.35 |
| Databricks | 3 | 38.71 | 4.35 | 25.68 | 3.01 | 30.03 | 71.74 |
| Databricks | 4 | 38.81 | 4.12 | 25.95 | 2.93 | 30.08 | 71.82 |
| Databricks | 5 | 40.27 | 4.39 | 25.46 | 3.02 | 29.84 | 73.13 |

## Consistency

| Workload | Platform | Median s | Mean s | Min–max s | Sample SD s | CV |
|---|---|---:|---:|---:|---:|---:|
| Batch | Snowflake | 20.17 | 20.40 | 19.93–21.20 | 0.51 | 2.51% |
| Batch | Databricks | 38.90 | 39.35 | 38.71–40.27 | 0.76 | 1.93% |
| MERGE | Snowflake | 16.76 | 20.17 | 14.63–30.03 | 6.73 | 33.38% |
| MERGE | Databricks | 4.39 | 4.55 | 4.12–5.43 | 0.51 | 11.20% |
| Refresh | Snowflake | 7.67 | 7.84 | 7.19–8.40 | 0.51 | 6.55% |
| Refresh | Databricks | 25.93 | 25.87 | 25.46–26.31 | 0.32 | 1.25% |
| Reports | Snowflake | 3.78 | 3.82 | 3.67–4.12 | 0.18 | 4.61% |
| Reports | Databricks | 3.02 | 3.04 | 2.93–3.15 | 0.08 | 2.65% |

Databricks had lower relative variation in all four workloads. For batch processing Snowflake had the smaller absolute standard deviation. Which measure matters depends on whether a team budgets variation in seconds or as a proportion of duration.

## From workloads to individual statements

All 50 supplied non-dashboard observations carried the same benchmark ID and a passing iteration status. Statement timers have slightly different boundaries from workload timers. Medians of separate operations do not generally add to the median workload duration.

| Statement | Snowflake median s | Databricks median s | Faster platform |
|---|---:|---:|---|
| Transaction enrichment | 13.207 | 19.394 | Snowflake 1.47× |
| Initial daily balance calculation | 6.881 | 19.359 | Snowflake 2.81× |
| MERGE | 16.763 | 4.386 | Databricks 3.82× |
| Delete outdated balances | 3.028 | 1.800 | Databricks 1.68× |
| Recalculate and insert balances | 4.962 | 23.932 | Snowflake 4.82× |

The initial daily balance calculation accounted for about 68% of the mean gap between the two batch statements combined. Databricks completed deletion sooner, but the subsequent recalculation dominated its refresh duration. Dashboard findings measure completion of the full concurrent workload. No individual report latency ranking is inferred.

## Why the Snowflake MERGE varied

Every run inserted 900,000 rows and updated 100,000. All reported 100% scan-cache utilisation, zero recorded provisioning, overload queueing, repair and transaction blocking, and no reported local or remote spill.

| Run | Server s | Compilation s | Execution s | Scanned MiB | Written MiB | Partitions |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 15.068 | 0.448 | 14.620 | 135.19 | 136.66 | 8/34 |
| 2 | 16.688 | 0.277 | 16.411 | 142.93 | 134.49 | 9/34 |
| 3 | 29.954 | 0.230 | 29.724 | 103.25 | 106.57 | 7/34 |
| 4 | 24.148 | 0.158 | 23.990 | 135.95 | 134.31 | 8/34 |
| 5 | 14.561 | 0.270 | 14.291 | 141.39 | 132.73 | 8/34 |

Run 3 scanned 27% less and wrote 19.7% less than Run 5 but took more than twice as long. Client overhead and compilation do not explain the gap.

| Operator profile | Run 3 | Run 5 |
|---|---:|---:|
| MERGE share | 90.91% | 97.12% |
| Processing within MERGE, share of step | 84.09% | 90.95% |
| Synchronisation within MERGE | 1.14% | 1.23% |
| Remote I/O within MERGE | 5.68% | 4.94% |
| Combined joins | 6.82% | 0.41% |

Applying these shares to execution duration gives approximate MERGE times of 27.02 and 13.88 seconds. The difference accounts for about 85% of the 15.43-second execution gap. Processing within MERGE accounts for roughly 12 additional seconds. The plans showed matching operator types and intermediate row counts. The profiles locate the extra work but do not establish why processing slowed. Cached scans can coexist with remote I/O for other operations.

## Overnight aggregation and balance refresh

The profiles below correspond to each platform's median client-side statement. Reported task time can overlap across workers. Snowflake percentages are relative to a processing step. Comparing a Databricks task duration directly with a Snowflake operator percentage would be misleading.

| Statement | Platform and run | Client s | Server s | Compilation s | Execution s | Inserted rows |
|---|---|---:|---:|---:|---:|---:|
| Overnight balances | Snowflake 4 | 6.881 | 6.701 | 0.214 | 6.487 | 20,000,000 |
| Overnight balances | Databricks 4 | 19.359 | 19.198 | 0.248 | 18.943 | 20,000,000 |
| Recalculation | Snowflake 2 | 4.962 | 4.828 | 0.232 | 4.596 | 400,000 |
| Recalculation | Databricks 4 | 23.932 | 23.756 | 0.188 | 23.561 | 400,000 |

### Overnight processing

Both profiles show 98,969,072 posted transactions and 20 million account-day results. Snowflake scanned all 16 micro-partitions from cache and wrote 148.19 MiB. Aggregation accounted for 48.19% of the main step, table materialisation 32.93%, window processing 14.06% and scanning 4.62%. The separate CREATE TABLE step has its own percentage scale.

Databricks read a single file with one row group, scanned 100 million rows and wrote 148.23 MiB across 16 files. Stage 821 used one task and lasted 14.741 s. Stage 823 used 16 tasks and lasted 3.019 s. The shuffle redistributed 98.97 million records and read 1.31 GiB locally. Reported operator times included 17.962 s for shuffle, 8.707 s for writing, 5.808 s for final aggregation, 2.527 s for sorting and 0.413 s for the window. Total task time was 38.024 s, including 37.471 s of Photon time.

The single-task stage and data layout are candidates for a controlled follow-up. The experiment does not establish how a different file layout would change elapsed time.

### Balance recalculation

Both profiles show 99,859,793 posted transactions, 20.2 million intermediate balances and 400,000 inserted records. Snowflake scanned all 17 partitions across the inputs with 100% scan-cache utilisation. Aggregates accounted for 71.31% of the step, the window 15.76% and the insert 0.78%.

The Databricks statement took 23.489–24.027 s of server time across the five runs. Run 4 reported 40.838 s of task time, including 40.534 s of Photon time. Stage 872 ran two tasks over 19.206 s. The largest shuffle processed 99.17 million rows and recorded 21.706 s of operator time. A second shuffle processed 20.2 million rows in 4.533 s of operator time. The window recorded 0.309 s and the final write 1.156 s.

The two operators reported about 1.96 GiB of local shuffle reads combined, although the query-history summary reported zero shuffle MiB. Preserve both observations. The summary alone would have missed a substantial part of the operator activity. The profile does not establish the reason for the reporting difference.

**Shared design opportunity.** All 200,000 accounts received changes. Both engines calculated 101 days of balances and retained two days, filtering out 98.02% of intermediate balance rows. Carrying forward each account's last valid opening balance could restrict the transaction input to 1.9 million rows plus the opening-balance lookup. Test late corrections, dormant accounts and reversals before adopting this design. The logical reduction is not a measured speedup.

## Commercial analysis

### Break-even and repeated workload costs

At $5.265/hour versus $3.64/hour, Snowflake reaches cost parity at approximately 69.14% of Databricks' runtime. The corresponding time reduction is 30.86%. These comparisons value measured seconds at the regional running rates.

| Workload | Snowflake break-even s at Databricks median | Snowflake observed median s | Mean cost SF / DBX in USD | Lower median cost |
|---|---:|---:|---:|---|
| Batch | 26.89 | 20.17 | 0.02983 / 0.03979 | Snowflake, 25.0% |
| MERGE | 3.03 | 16.76 | 0.02950 / 0.00460 | Databricks, 81.9% |
| Refresh | 17.93 | 7.67 | 0.01147 / 0.02615 | Snowflake, 57.2% |
| Reports | 2.09 | 3.78 | 0.00558 / 0.00307 | Databricks, 44.8% |

For one of each workload, the median favours Snowflake and the mean favours Databricks. This reversal reflects the longer Snowflake MERGEs in runs 3 and 4. The mean better represents expenditure across these repeated cycles, while the median describes their midpoint.

| Measure | Snowflake | Databricks |
|---|---:|---:|
| Median cycle duration | 48.24 s | 72.35 s |
| Mean cycle duration | 52.22 s | 72.81 s |
| Median cycle cost | $0.0706 | $0.0732 |
| Mean cycle cost | $0.0764 | $0.0736 |
| Cycle CV | 12.05% | 1.84% |

### When the bank needs current balances

For paired MERGE and refresh times, Snowflake had a 20.3% shorter median. Databricks had a 13.2% lower median cost and about 24.9% lower mean cost.

| Measure | Snowflake | Databricks |
|---|---:|---:|
| Median time | 23.96 s | 30.08 s |
| Mean time | 28.01 s | 30.41 s |
| Median cost | $0.0350 | $0.0304 |
| Mean cost | $0.0410 | $0.0307 |
| CV | 24.06% | 2.53% |

| Illustrative deadline | Snowflake passes | Databricks passes |
|---|---:|---:|
| 25 s | 3/5 | 0/5 |
| 30 s | 3/5 | 1/5 |
| 32 s | 3/5 | 5/5 |
| 35 s | 4/5 | 5/5 |
| 40 s | 5/5 | 5/5 |

Neither platform met a 25-second target in every trial. At 32 seconds Databricks met the deadline in all five, despite a slower median. These counts cover two SQL workloads only. Ingestion, orchestration, validation and dashboard publication would consume additional time in a live service.

### Illustrative daily mixes

Multiply the four workload counts by the corresponding mean costs above using unrounded values. One reports workload represents 20 queries. Each update is assumed to have the same work and starting volume as the benchmark.

| Scenario | Batch | MERGE | Refresh | Reports | Snowflake | Databricks | Lower modelled cost |
|---|---:|---:|---:|---:|---:|---:|---|
| Overnight reporting | 1 | 0 | 0 | 1 | $0.0354 | $0.0429 | Snowflake 17.4% |
| Daily operations | 1 | 1 | 1 | 10 | $0.1266 | $0.1013 | Databricks 20.0% |
| Hourly updates | 1 | 24 | 24 | 10 | $1.0688 | $0.8085 | Databricks 24.4% |

These are sensitivity tests. A day of accumulating updates was not executed. The calculation assumes stable data volume, unchanged physical layouts and no workload overlap. It excludes idle time, minimum charges and contract terms. For procurement, obtain the actual schedule, test representative skew and concurrency, and compare isolated billing records alongside deadline attainment.

## Engineering discoveries before the full-scale run

### Pricing and configuration checks

The original Oregon warehouse reported ADAPTIVE even though the creation SQL requested X-Small Gen2. In a controlled pair of creation tests in that account, omitting WAREHOUSE_TYPE produced Adaptive and explicitly specifying STANDARD produced X-Small Gen2. The cause of the account-specific default remains unresolved. The runner now requests STANDARD explicitly and checks the resulting configuration before setup.

The Oregon Adaptive MERGE consumed 0.002362347 total metered credits. At the original $3 assumption this represents about $0.00709 before billing adjustments, versus $0.00175 from the fixed-rate formula. The old fixed-rate comparisons were excluded. The final Snowflake account moved to AWS Ireland to match Databricks. Region and warehouse architecture changed together, so geography cannot be isolated.

For 30 December, three Databricks cluster intervals totalled 2,631.026 seconds between scale-up and scale-down. Recorded consumption of 2.923894 DBUs implies 4.0007 DBUs/hour, within 0.02% of four. The Ireland list price was $0.91 per DBU, 30% above the original $0.70 assumption. This verifies the modelling basis for this configuration. It does not isolate benchmark-only expenditure.

### Failure testing

Initially the balance dashboard read a table built before the MERGE. A separate refresh now processes affected accounts. Both platforms returned 11 April 2026 as the latest date and reconciled the quick-test net total of −213,956,263.28 with zero difference.

Aggregate daily totals alone missed corrupted running balances. Adding 1,000 to every running balance in a read-only simulation produced 99,859 violations on each platform versus zero on original data. A constant offset breaks the first record per active posted account, then cancels in subsequent differences. The LAG check now runs after each iteration.

### Small-scale diagnostic runs

- In Ireland, the two-run quick test favoured Snowflake on all four median times. At full scale the MERGE and dashboard rankings reversed. Input scale, history per account, change volume and repetition count changed together.
- The small Snowflake Gen2 MERGE fell from 0.915 to 0.657 server seconds. Compilation accounted for 181 of 258 ms saved. Databricks fell from 6.445 to 3.091 s, with 3.172 s of the 3.354 s reduction in execution. Neither pair establishes a general warm-up effect.
- Earlier Delta history versions 27 and 29 each recorded 900 inserts, 100 updates, one deletion vector, eight files added and zero target files removed. The MERGE operation fell from 4.617 to 2.193 s. Scanning fell by 1.088 s, rewriting by 0.686 s and source materialisation by 0.589 s.
- Databricks history became visible after a delay. Query IDs allow follow-up without rerunning workloads. Client duration minus server duration includes connector and measurement differences. It cannot isolate network latency.

## Priorities for a customer pilot

1. Establish the deadline for usable balances and the business impact of missing it. Test across multiple sessions with production-like transaction skew.
2. Compare opening-balance carry-forward with the historical rebuild and validate each account-day against an independent reference.
3. Vary Databricks file layout and task parallelism one factor at a time. Investigate Snowflake MERGE variation across physical layouts and compute sizes.
4. Replay representative user concurrency, capture per-user latency and reconcile isolated billing before extrapolating costs. Assess governance, resilience and migration separately.
