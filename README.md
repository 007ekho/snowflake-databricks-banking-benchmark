# Snowflake vs Databricks: a banking workload comparison

A small, repeatable test that runs the same banking work on Snowflake and Databricks, then compares how long it takes and what it costs.

> **Scope:** this is a record of one small test, not an overall verdict on Snowflake or Databricks. The results apply only to the data, queries, warehouse sizes and settings described here. Run it yourself with your own setup before drawing conclusions.

## Problem statement

Choosing a data platform is a big decision for a bank, and speed and cost are only part of it. A bank also has to ask:

| Question | Covered by this test? |
|---|---|
| **Security:** who can see which data, and is every access recorded? | No |
| **Regulation:** where is the data stored, and does that meet the rules? | No |
| **Reliability:** what happens when something fails? | No |
| **Skills:** can our team build on it and support it? | No |
| **Lock-in:** how hard would it be to leave later? | No |
| **Speed:** how long does our work take? | **Yes** |
| **Cost:** what does running that work cost? | **Yes, estimated** |

A platform that fails on security or regulation may be ruled out however fast or cheap it is. Speed and cost help compare the platforms that remain.

**This project looks only at speed and cost.** They can be measured with a repeatable test, but clear answers are hard to find:

- Many published benchmarks come from the vendors themselves, and they often disagree.
- General benchmarks don't look like a bank's working day.
- Speed alone is misleading. A faster platform can still cost more if its hourly price is higher.

So the question we tested is: **for three common banking workloads, how long does each platform take, and what does it cost to run?**

## Why this matters

A bank's data platform has to handle three different kinds of pressure:

| Time of day | What happens | What goes wrong if it is slow |
|---|---|---|
| Overnight | Every transaction is processed and balances are calculated | Morning reports are late |
| Each day | New and corrected transactions arrive | Teams work from out-of-date figures |
| Working hours | Many analysts open reports together | People wait, or queries queue |

A platform can be strong at one of these and weaker at another. This project tests them separately, so the results can be read one workload at a time.

## Our approach

Keep the data, queries and method the same on both platforms:

1. **Same data.** Both platforms generate identical fake transactions from the same formulas. No real customer data is used.
2. **Same work.** Both run the same SQL for all three tests.
3. **Similar compute.** Each uses its smallest standard option: Snowflake X-Small (Gen2) and Databricks 2X-Small (Serverless SQL).
4. **Data check first.** `run_all.py` compares row counts and total amounts, and stops if they differ.
5. **Middle result of three.** Each test runs three times and the median is kept, so one unusually slow or fast run doesn't decide the outcome.
6. **No cached answers.** Result caching is switched off, so each query is really run.

## How it fits together

```mermaid
flowchart TD
    A["run_all.py"] --> B["setup()<br/>Create the fake bank data"]
    B --> SF[("Snowflake<br/>X-Small Gen2")]
    B --> DB[("Databricks<br/>2X-Small Serverless")]
    SF --> C{"data_total()<br/>Does the data match?"}
    DB --> C
    C -- No --> X["Stop"]
    C -- Yes --> T["test()<br/>Run on each platform, 3 times"]

    T --> T1["Test 1: Overnight batch<br/>BATCH"]
    T --> T2["Test 2: Daily update<br/>DAILY_UPDATE"]
    T --> T3["Test 3: Dashboards<br/>dashboard() and all_users()"]

    T1 --> R["timed()<br/>Median time and estimated cost"]
    T2 --> R
    T3 --> R
    R --> F["results_snowflake.csv<br/>results_databricks.csv"]
    F --> P["compare()<br/>comparison.html"]
```

## The tests

The default settings create 100 days of history with 1 million transactions a day: **100 million transactions across 200,000 accounts**.

### 1. Overnight batch

Joins every transaction to its account, then calculates a daily total and running balance for each account.

**Measures:** large joins, grouping and table building.

### 2. Daily update

Merges 1 million rows into the main table with a single `MERGE`. 10% correct existing transactions and 90% are new.

**Measures:** updating a large table without rebuilding it.

### 3. Dashboards

Opens 10 connections, and each one runs two reports at the same time as the others:

- transactions by day and type for one branch and month
- the 20 accounts with the lowest balance in a branch

**Measures:** how well the platform copes with many people at once.

## How cost is calculated

```
estimated cost = median seconds / 3600 x price per running hour
```

| Platform | Price per running hour | Based on |
|---|---|---|
| Snowflake | $4.05 | 1.35 credits x $3.00 (Enterprise) |
| Databricks | $2.80 | 4 DBUs x $0.70 (Serverless SQL) |

We used **US list prices for both platforms**. Your own prices may differ, so change `HOURLY` in `bank_test.py` to match your accounts.

## Results

Measured on 30 December 2026, using the default settings (100 million transactions). Each figure is the median of three runs.

| Test | Snowflake time | Databricks time | Snowflake cost | Databricks cost | Faster | Cheaper |
|---|---|---|---|---|---|---|
| Overnight batch | 16.2s | 40.8s | $0.0182 | $0.0317 | Snowflake, 2.5x | Snowflake, 43% |
| Daily update | 11.1s | 5.4s | $0.0125 | $0.0042 | Databricks, 2.1x | Databricks, 66% |
| Dashboards | 2.3s | 3.4s | $0.0026 | $0.0027 | Snowflake, 1.5x | Too close to call |

![Bar charts comparing Snowflake and Databricks on time and estimated cost for the three tests](results_chart.png)

_Lower is better. Each chart has its own scale._

### Test conditions

| Condition | What we used |
|---|---|
| Data | 100 million generated transactions, 200,000 accounts |
| Daily change | 1 million rows (10% corrections, 90% new) |
| Users at once | 10 connections, two reports each |
| Snowflake | X-Small Gen2 warehouse |
| Databricks | 2X-Small Serverless SQL warehouse, maximum 1 cluster |
| Tuning | None, default settings on both |
| Result cache | Off on both |
| Runs | Three per test in one session, median reported |
| Prices | US list prices, running time only |

### What we observed

Under these conditions:

- **Overnight batch:** Snowflake finished in less time and at a lower estimated cost.
- **Daily update:** Databricks finished in less time and at a lower estimated cost.
- **Dashboards:** Snowflake finished in less time. The estimated costs were almost equal.

We measured how long each test took, not why. Finding the cause would mean studying the query profiles on each platform.

### Data check

Both platforms held the same row counts and total amounts before and after the tests.

| Check | Snowflake | Databricks |
|---|---|---|
| Rows after setup | 100,000,000 | 100,000,000 |
| Total amount after setup | 499,990,989,574.16 | 499,990,989,574.16 |
| Rows after the tests | 100,900,000 | 100,900,000 |
| Total amount after the tests | 504,491,939,269.94 | 504,491,939,269.94 |

### Effect of data size

We ran the same tests at two sizes. The small run had 100,000 transactions and a daily change of 1,000 rows. The large run had 100 million transactions and a daily change of 1 million rows. Everything else stayed the same.

| Test | Snowflake, small | Databricks, small | Snowflake, large | Databricks, large |
|---|---|---|---|---|
| Overnight batch | **2.4s** ($0.0027) | 4.1s ($0.0032) | **16.2s** ($0.0182) | 40.8s ($0.0317) |
| Daily update | **1.2s** ($0.0014) | 3.7s ($0.0028) | 11.1s ($0.0125) | **5.4s** ($0.0042) |
| Dashboards | **1.5s** ($0.0017) | 1.9s ($0.0015) | **2.3s** ($0.0026) | 3.4s ($0.0027) |

_Bold marks the shorter time at each size._

- **The daily update result reversed.** Snowflake was about 3 times faster on the small run, and Databricks was about 2 times faster on the large one.
- **The overnight batch gap widened,** from 1.7 times to 2.5 times in Snowflake's favour.
- **Dashboard times changed least.** Both platforms took less than twice as long with 1,000 times more data, which suggests much of that time is fixed overhead, such as starting each query and the network trip.

**The size of the data changed which platform was faster,** so results from one size should not be assumed to hold at another.

### How to read these results

| These results do show | These results do not show |
|---|---|
| How these exact queries ran on this data | Which platform is better overall |
| Time and estimated cost at the smallest warehouse sizes | How either platform performs at larger sizes |
| Performance with default settings | What either platform can do once tuned |
| 10 connections at once | Behaviour with hundreds of users |
| Batch, merge and reporting SQL | Machine learning, streaming or file loading |
| Speed and estimated cost | Security, regulation, reliability, skills or lock-in |

## Run it yourself

You need Python 3.10 or higher, a Snowflake account and a Databricks account with a 2X-Small Serverless SQL warehouse (maximum 1 cluster). The script creates the Snowflake warehouse for you.

**1. Install the packages**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install snowflake-connector-python databricks-sql-connector plotly python-dotenv
```

**2. Copy `.env.example` to `.env` in this folder**

```
SF_ACCOUNT=your-account-identifier
SF_USER=your-username
SF_KEY_FILE=rsa_key.p8

DBX_HOST=your-server-hostname
DBX_PATH=your-http-path
DBX_TOKEN=your-token
```

Snowflake uses [key-pair login](https://docs.snowflake.com/en/user-guide/key-pair-auth). Never commit `.env` or the `.p8` key file.

**3. Run everything**

```bash
python run_all.py
```

For a quick check first, set `ROWS_PER_DAY = 10_000` in `bank_test.py`.

### Repeating or extending the test

- **To repeat our test,** keep the settings at the top of `bank_test.py` and use the warehouse sizes in [Test conditions](#test-conditions). Expect your times to differ: network, platform updates and load all affect them.
- **To test your own case,** change one thing at a time, such as `ROWS_PER_DAY`, `USERS` or the warehouse size. Keep it matched on both platforms. If you change a warehouse size, update `HOURLY` too. The script won't resize an existing Snowflake warehouse, so change `BANK_WH` in Snowflake.
- **When you share results,** include your own version of the test conditions table, so readers know what was measured.

## Files

| File | Purpose |
|---|---|
| `bank_test.py` | Data setup, the three tests and the chart |
| `run_all.py` | Runs every step in order |
| `results_snowflake.csv`, `results_databricks.csv` | Time and cost for each test |
| `comparison.html` | Interactive chart |
| `results_chart.png` | Picture of the chart shown in this README |

## Limitations

- **Costs are estimates.** They cover running time only. A real bill also includes idle time, storage and any discounts.
- **The compute is similar, not identical.** The two platforms don't publish matching hardware sizes.
- **Neither platform is tuned.** Both use default table layouts.
- **File loading isn't tested.** The data is created inside each platform.
- **The data is evenly spread.** Real bank data is less regular, with some accounts far busier than others.
- **We tested two data sizes and one warehouse size.** The daily update result changed between the two sizes, so other sizes could give different results again.
- **The tests are short.** Most finish in seconds, so small delays have a visible effect.
- **Times are measured from a laptop.** They include the network trip to each platform.
