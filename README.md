# Snowflake vs Databricks | Banking workload benchmark

**How quickly can a bank make corrected balances available to analysts, and what does that work cost?** This benchmark follows 100 million synthetic transactions through overnight processing, a daily update, balance maintenance and concurrent reporting on AWS Ireland.

**Where the timer stops changes the recommendation.** Databricks completed the median transaction update in 4.39 seconds, compared with 16.76 seconds on Snowflake. Once the bank also needed refreshed balances, Snowflake finished sooner in three of five trials. Databricks delivered the combined workload more consistently and at a lower estimated mean cost.

[Methodology and pricing](docs/methodology.md) · [Execution profiles and commercial analysis](docs/technical_findings.md)

## Results at a glance

Five iterations per platform on 31 December 2026. Each row shows the median client duration and estimated cost per execution at regional list prices. Lower values are better.

| Workload | Snowflake time | Databricks time | Snowflake USD | Databricks USD | Speed advantage |
|---|---:|---:|---:|---:|---|
| Overnight batch | **20.17 s** | 38.90 s | **0.0295** | 0.0393 | Snowflake 1.93× |
| Daily MERGE | 16.76 s | **4.39 s** | 0.0245 | **0.0044** | Databricks 3.82× |
| Balance refresh | **7.67 s** | 25.93 s | **0.0112** | 0.0262 | Snowflake 3.38× |
| Dashboards | 3.78 s | **3.02 s** | 0.0055 | **0.0031** | Databricks 1.25× |


### Execution time and estimated compute cost

![Snowflake and Databricks banking workload performance and cost comparison](results_chart.png)

*Lower values indicate better performance or lower estimated cost.
Each chart uses an independent vertical scale. Results represent
the median of five benchmark iterations.*

[Download the interactive Plotly comparison](comparison.html)


The dashboard timer covers all 20 reports across ten concurrent connections. Each connection runs its two reports sequentially. The overnight batch includes both enrichment and calculation of daily balances.

## Which workload matters most?

| Customer priority | Evidence from these runs | Recommendation for the next pilot |
|---|---|---|
| Finish overnight processing earlier | Snowflake took 48% less median time and cost about 25% less per median batch. | Start with Snowflake and test month-end volume. |
| Apply frequent transaction corrections | Databricks completed the MERGE faster in all five trials. | Start with Databricks and test corrections spread across older dates. |
| Publish refreshed balances | Median MERGE plus refresh was 23.96 s on Snowflake and 30.08 s on Databricks. At an illustrative 32-second deadline, the respective pass counts were 3/5 and 5/5. | Agree the deadline and acceptable miss rate before selecting a platform. |
| Serve concurrent reports | Databricks finished the ten-user workload in 3.02 s versus 3.78 s. | Test the actual peak user count and measure per-user latency. |

For one execution of each workload, Snowflake had the lower median estimated cost ($0.0706 versus $0.0732). Databricks had the lower mean ($0.0736 versus $0.0764). Two slower Snowflake updates changed the ranking. See the [five individual cycles, deadline sensitivity and workload mixes](docs/technical_findings.md#commercial-analysis).

## How the benchmark works

| Configuration | Snowflake | Databricks |
|---|---|---|
| Region | AWS Ireland | AWS Ireland |
| Compute | Enterprise, Standard Gen2 X-Small | Premium Serverless SQL 2X-Small, one cluster |
| Regional running rate | $5.265/hour | $3.64/hour |
| Result reuse | Disabled | Disabled |

Both platforms generate the same logical inputs with deterministic SQL. Each iteration rebuilds the baseline, applies 900,000 inserts and 100,000 corrections, refreshes balances, then runs the reports. The 200,000 accounts span 100 historical days. No customer data is used.

The runner checks the initial count and total, then checks five integrity rules after every iteration. All five cross-platform comparisons passed. The checks cover aggregate consistency and balance arithmetic. They leave row-by-row equivalence and individual report contents unverified.

## What the profiles revealed

- **Snowflake MERGE variability.** The slowest statement took 30.02 s against 14.63 s for the fastest. It scanned less data. The operator profile places most of the additional time in MERGE processing.
- **Databricks aggregation.** The overnight scan read one file. The longest stage ran one task for 14.74 s. Both analytical profiles showed substantial local shuffle activity.
- **A shared optimisation opportunity.** Both engines calculated 20.2 million daily balances during refresh and retained 400,000. A future test could carry forward opening balances and process only affected dates.

These examples identify where time was spent. Establishing the effect of a different layout or algorithm requires a controlled comparison.

## Reproduce the benchmark

Use a dedicated sandbox. The scripts create resources and replace benchmark tables. Both providers may charge for setup, testing, validation and idle time. Archive previous outputs before running.

1. Use Python 3.10+ with compatible dependencies, Chrome for PNG export and a configured Snowflake key pair. The recorded run used Python 3.15.3. The script requests SYSADMIN and provisions BANK_WH_GEN2 and BANK_BENCH.PUBLIC. Provide a Databricks warehouse and access to create and use workspace.bank_bench.
2. From the repository root, prepare the environment.

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r requirements.txt
   cp -n .env.example .env
   ```

3. Set SF_ACCOUNT, SF_USER, SF_KEY_FILE, DBX_HOST, DBX_PATH and DBX_TOKEN in the local .env file. Keep credentials and private keys out of Git.
4. Check QUICK_TEST in bank_test.py. True runs two 100,000-row trials per platform. False runs the five 100-million-row trials documented here. Verify the region, warehouse configuration and HOURLY rates for your accounts.
5. Run `python run_all.py`. To regenerate charts from existing summaries without querying the warehouses, run `python bank_test.py compare`.

| Output | Contents |
|---|---|
| `results_<platform>.csv` | Four workload medians and estimated costs |
| `raw_results_<platform>.csv` | 20 individual workload observations per platform |
| `statement_results_<platform>.csv` | 125 timed SQL statements per platform, including query IDs |
| `comparison.html` and `results_chart.png` | Interactive and static comparisons |

## Limits on interpretation

The test uses uniform account activity, one compute configuration per platform and five sequential iterations. Physical data layouts, retained caches and execution order can affect results. Pricing covers measured execution time and excludes idle time, minimum charges, discounts and other operating costs. The results cannot establish production reliability or decide a bank’s security, regulatory or governance requirements.
