import csv, os, statistics, sys, time
from concurrent.futures import ThreadPoolExecutor
from dotenv import load_dotenv
import kaleido  # for exporting plotly charts to PNG  
from validation import validate_data  
from contextlib import closing, ExitStack
from datetime import datetime, timezone
from statement_metrics import measure_statement 
load_dotenv()
# ---------- Settings: keep these the same for both platforms ----------
DAYS = 100                  # days of bank history
ROWS_PER_DAY = 1_000_000   # 100 days x 1 million = 100 million transactions
ACCOUNTS = 200_000
USERS = 10                  # dashboard users at the same time
RUNS = 3                    # repeat everything and use the middle result

# DAYS = 100
# ROWS_PER_DAY = 1_000
# ACCOUNTS = 200_000
# USERS = 10
# RUNS = 2



# US list price per running hour. Change these to match your accounts.
HOURLY = {
    "snowflake": 1.35 * 3.00,   # X-Small Gen2 credits x Enterprise price
    "databricks": 4 * 0.70,     # 2X-Small DBUs x Serverless SQL price
}

# ---------- Connections ----------
def connect(platform):
    if platform == "snowflake":
        import snowflake.connector
        con = snowflake.connector.connect(
            account=os.environ["SF_ACCOUNT"], user=os.environ["SF_USER"],
            private_key_file=os.environ["SF_KEY_FILE"], role="SYSADMIN")
        # Explicitly provision Standard X-Small Gen2 compute
        start = [
            """CREATE WAREHOUSE IF NOT EXISTS bank_wh_gen2
            WAREHOUSE_TYPE = 'STANDARD'
            WAREHOUSE_SIZE = 'XSMALL'
            GENERATION = '2'
            AUTO_SUSPEND = 60
            INITIALLY_SUSPENDED = TRUE""",

            "CREATE DATABASE IF NOT EXISTS bank_bench",
            "USE WAREHOUSE bank_wh_gen2",
            "USE SCHEMA bank_bench.public",
            "ALTER SESSION SET USE_CACHED_RESULT = FALSE"
        ]
    else:
        from databricks import sql
        con = sql.connect(
            server_hostname=os.environ["DBX_HOST"], http_path=os.environ["DBX_PATH"],
            access_token=os.environ["DBX_TOKEN"])
        start = [
            "CREATE SCHEMA IF NOT EXISTS workspace.bank_bench",
            "USE CATALOG workspace",
            "USE SCHEMA bank_bench",
            "SET use_cached_result = false"]
    try:
        for statement in start:
            cur = con.cursor()

            try:
                cur.execute(statement)
            finally:
                cur.close()

        return con

    except BaseException:
        con.close()
        raise

# Execute SQL and release the cursor after use
def run(con, query):
    cur = con.cursor()

    try:
        cur.execute(query)
        return cur.fetchall()
    finally:
        cur.close()

# ---------- Fake bank data: same formulas, so same rows on both ----------
def numbers(platform, n):
    if platform == "snowflake":
        return f"""(SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) - 1 AS id
                    FROM TABLE(GENERATOR(ROWCOUNT => {n})))"""
    return f"(SELECT id FROM range({n}))"

def fake_transactions(source):
    return f"""
SELECT txn_id,
       MOD(txn_id * 7919, {ACCOUNTS}) AS account_id,
       DATEADD(day, day_no, DATE '2026-01-01') AS txn_date,
       CAST(MOD(txn_id * 104729, 999983) / 100 AS DECIMAL(12,2)) AS amount,
       CASE MOD(txn_id, 7) WHEN 0 THEN 'SALARY' WHEN 1 THEN 'TRANSFER_IN'
            WHEN 2 THEN 'CARD' WHEN 3 THEN 'CASH' WHEN 4 THEN 'BILL'
            WHEN 5 THEN 'TRANSFER_OUT' ELSE 'FEE' END AS txn_type,
       CASE WHEN MOD(txn_id, 97) = 0 THEN 'FAILED' ELSE 'POSTED' END AS status
FROM ({source}) s"""

def setup(platform):
    with closing(connect(platform)) as con:
        create_data(platform, con)

def create_data(platform, con):
    print("Creating accounts...")
    run(con, f"""
CREATE OR REPLACE TABLE accounts AS
SELECT id AS account_id,
       CASE MOD(id, 5) WHEN 0 THEN 'Manchester' WHEN 1 THEN 'Lagos'
            WHEN 2 THEN 'Mumbai' WHEN 3 THEN 'Sao Paulo' ELSE 'Warsaw' END AS branch,
       CASE MOD(id, 3) WHEN 0 THEN 'CURRENT' WHEN 1 THEN 'SAVINGS'
            ELSE 'BUSINESS' END AS account_type
FROM {numbers(platform, ACCOUNTS)} n""")

    print("Creating transaction history...")
    run(con, "CREATE OR REPLACE TABLE raw_transactions AS" + fake_transactions(f"""
    SELECT d.id * {ROWS_PER_DAY} + n.id AS txn_id, CAST(d.id AS INT) AS day_no
    FROM {numbers(platform, DAYS)} d
    CROSS JOIN {numbers(platform, ROWS_PER_DAY)} n"""))

    # One day of changes: 10% correct old transactions, 90% are new
    print("Creating the next day's transactions...")
    first_id = DAYS * ROWS_PER_DAY - ROWS_PER_DAY // 10
    run(con, "CREATE OR REPLACE TABLE new_transactions AS" + fake_transactions(f"""
    SELECT {first_id} + n.id AS txn_id,
           CASE WHEN n.id < {ROWS_PER_DAY // 10} THEN {DAYS - 1} ELSE {DAYS} END AS day_no
    FROM {numbers(platform, ROWS_PER_DAY)} n"""))
    run(con, "UPDATE new_transactions SET amount = amount + 1")
    print("Rows, total amount:", *run(con, "SELECT COUNT(*), SUM(amount) FROM raw_transactions")[0])

# ---------- Test 1: overnight batch ----------
BATCH = ["""
CREATE OR REPLACE TABLE transactions AS
SELECT t.txn_id, t.account_id, t.txn_date, t.amount, t.txn_type, t.status,
       a.branch, a.account_type
FROM raw_transactions t
JOIN accounts a ON t.account_id = a.account_id""", """
CREATE OR REPLACE TABLE daily_balance AS
SELECT account_id, branch, txn_date, day_total, txn_count,
       SUM(day_total) OVER (PARTITION BY account_id ORDER BY txn_date
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_balance
FROM (
    SELECT account_id, branch, txn_date, COUNT(*) AS txn_count,
           SUM(CASE WHEN txn_type IN ('SALARY', 'TRANSFER_IN')
                    THEN amount ELSE -amount END) AS day_total
    FROM transactions
    WHERE status = 'POSTED'
    GROUP BY account_id, branch, txn_date
) d"""]

# ---------- Test 2: daily update ----------
DAILY_UPDATE = ["""
MERGE INTO transactions t
USING (
    SELECT n.txn_id, n.account_id, n.txn_date, n.amount, n.txn_type, n.status,
           a.branch, a.account_type
    FROM new_transactions n
    JOIN accounts a ON n.account_id = a.account_id
) s
ON t.txn_id = s.txn_id
WHEN MATCHED THEN UPDATE SET amount = s.amount, status = s.status
WHEN NOT MATCHED THEN INSERT
    (txn_id, account_id, txn_date, amount, txn_type, status, branch, account_type)
    VALUES (s.txn_id, s.account_id, s.txn_date, s.amount, s.txn_type, s.status,
            s.branch, s.account_type)"""]



# ---------- Refresh balances after the daily MERGE ----------
# Recalculate balances for affected accounts from the earliest
# changed date, preserving historical running balances.

REFRESH_BALANCES = ["""
DELETE FROM daily_balance
WHERE account_id IN (
    SELECT DISTINCT account_id
    FROM new_transactions
)
AND txn_date >= (
    SELECT MIN(txn_date)
    FROM new_transactions
)
""", """
INSERT INTO daily_balance (
    account_id,
    branch,
    txn_date,
    day_total,
    txn_count,
    running_balance
)
WITH affected_accounts AS (
    SELECT DISTINCT account_id
    FROM new_transactions
),
daily_totals AS (
    SELECT
        t.account_id,
        t.branch,
        t.txn_date,
        COUNT(*) AS txn_count,
        SUM(
            CASE
                WHEN t.txn_type IN ('SALARY', 'TRANSFER_IN')
                THEN t.amount
                ELSE -t.amount
            END
        ) AS day_total
    FROM transactions t
    JOIN affected_accounts a
        ON t.account_id = a.account_id
    WHERE t.status = 'POSTED'
    GROUP BY
        t.account_id,
        t.branch,
        t.txn_date
),
recalculated_balances AS (
    SELECT
        account_id,
        branch,
        txn_date,
        day_total,
        txn_count,
        SUM(day_total) OVER (
            PARTITION BY account_id
            ORDER BY txn_date
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS running_balance
    FROM daily_totals
)
SELECT
    account_id,
    branch,
    txn_date,
    day_total,
    txn_count,
    running_balance
FROM recalculated_balances
WHERE txn_date >= (
    SELECT MIN(txn_date)
    FROM new_transactions
)
"""]



# ---------- Test 3: dashboards ----------
def dashboard(user):
    branch = ["Manchester", "Lagos", "Mumbai", "Sao Paulo", "Warsaw"][user % 5]
    month = user % 3 + 1
    return [f"""
SELECT txn_date, txn_type, COUNT(*) AS txns, SUM(amount) AS total
FROM transactions
WHERE branch = '{branch}' AND status = 'POSTED'
  AND txn_date >= DATE '2026-0{month}-01' AND txn_date < DATE '2026-0{month + 1}-01'
GROUP BY txn_date, txn_type
ORDER BY txn_date, txn_type""", f"""
SELECT account_id, SUM(txn_count) AS txns, MIN(running_balance) AS lowest_balance
FROM daily_balance
WHERE branch = '{branch}'
GROUP BY account_id
ORDER BY lowest_balance, account_id
LIMIT 20"""]



# Human-readable names for individual SQL statements
STATEMENT_NAMES = {
    "overnight_batch": [
        "transaction_enrichment",
        "daily_balance_calculation"
    ],
    "daily_update": [
        "merge_transactions"
    ],
    "balance_refresh": [
        "delete_outdated_balances",
        "insert_recalculated_balances"
    ],
    "dashboards": [
        "branch_transaction_report",
        "lowest_balance_report"
    ]
}

# ---------- Run, time and compare ----------
# Capture execution timestamp, duration and estimated cost
# Measure workload duration and retain individual SQL metrics
def timed(work, platform, workload, run_number, benchmark_id):

    timestamp = datetime.now(timezone.utc).isoformat()

    start = time.perf_counter()

    statement_records = work()

    seconds = time.perf_counter() - start

    workload_record = {
        "benchmark_id": benchmark_id,
        "platform": platform,
        "run_number": run_number,
        "workload": workload,
        "execution_timestamp": timestamp,
        "seconds": seconds,
        "cost_usd": round(seconds / 3600 * HOURLY[platform], 8),
        "validation_status": "PENDING"
    }

    return workload_record, statement_records
# Execute and measure individual SQL statements
def run_all(
    con,
    queries,
    platform,
    benchmark_id,
    run_number,
    workload,
    user_id=None
):
    records = []

    names = STATEMENT_NAMES[workload]

    if len(queries) != len(names):
        raise ValueError(
            f"Statement count mismatch for {workload}"
        )

    for query, name in zip(queries, names):

        record = measure_statement(
            con=con,
            query=query,
            platform=platform,
            benchmark_id=benchmark_id,
            run_number=run_number,
            workload=workload,
            statement_name=name,
            user_id=user_id
        )

        records.append(record)

    return records

# Execute concurrent dashboards and collect statement metrics
def all_users(cons, platform, benchmark_id, run_number):

    def run_user(user_id):
        return run_all(
            con=cons[user_id],
            queries=dashboard(user_id),
            platform=platform,
            benchmark_id=benchmark_id,
            run_number=run_number,
            workload="dashboards",
            user_id=user_id
        )

    with ThreadPoolExecutor(max_workers=len(cons)) as pool:

        user_results = list(
            pool.map(run_user, range(len(cons)))
        )

    # Combine individual user execution records
    return [
        record
        for records in user_results
        for record in records
    ]
# def test(platform):
#     cons = [connect(platform) for _ in range(USERS)]
#     con = cons[0]
#     run(con, "SELECT COUNT(*) FROM accounts")      # wake the warehouse, not timed
#     times = {"overnight_batch": [], "daily_update": [], "dashboards": []}
#     for number in range(1, RUNS + 1):
#         print(f"Run {number} of {RUNS}...")
#         times["overnight_batch"].append(timed(lambda: run_all(con, BATCH)))
#         times["daily_update"].append(timed(lambda: run_all(con, DAILY_UPDATE)))
#         times["dashboards"].append(timed(lambda: all_users(cons)))
#     print("Rows, total amount:", *run(con, "SELECT COUNT(*), SUM(amount) FROM transactions")[0])

#     with open(f"results_{platform}.csv", "w", newline="") as f:
#         out = csv.writer(f)
#         out.writerow(["test", "seconds", "cost_usd"])
#         for name, values in times.items():
#             seconds = statistics.median(values)
#             row = [name, round(seconds, 2), round(seconds / 3600 * HOURLY[platform], 4)]
#             out.writerow(row)
#             print(*row)


# ---------- Execute and measure benchmark workloads ----------
# Manage benchmark connections
def test(platform, benchmark_id):
    with ExitStack() as stack:
        cons = [
            stack.enter_context(closing(connect(platform)))
            for _ in range(USERS)
        ]

        return execute_benchmark(platform, cons, benchmark_id)


# Execute workloads and capture statement-level metrics
def execute_benchmark(platform, cons, benchmark_id):

    con = cons[0]

    # Calculate expected transaction count
    expected_rows = (
        DAYS * ROWS_PER_DAY
        + ROWS_PER_DAY
        - ROWS_PER_DAY // 10
    )

    validation_results = []
    raw_results = []
    statement_results = []

    # Wake the warehouse outside benchmark timing
    run(con, "SELECT COUNT(*) FROM accounts")

    for number in range(1, RUNS + 1):

        print(f"Run {number} of {RUNS}...")

        # Define benchmark workloads
        workloads = [
            (
                "overnight_batch",
                lambda: run_all(
                    con, BATCH, platform,
                    benchmark_id, number, "overnight_batch"
                )
            ),
            (
                "daily_update",
                lambda: run_all(
                    con, DAILY_UPDATE, platform,
                    benchmark_id, number, "daily_update"
                )
            ),
            (
                "balance_refresh",
                lambda: run_all(
                    con, REFRESH_BALANCES, platform,
                    benchmark_id, number, "balance_refresh"
                )
            ),
            (
                "dashboards",
                lambda: all_users(
                    cons, platform, benchmark_id, number
                )
            )
        ]

        iteration_results = []
        iteration_statements = []

        # Capture workload and individual statement timings
        for name, work in workloads:

            record, statements = timed(
                work,
                platform,
                name,
                number,
                benchmark_id
            )

            iteration_results.append(record)
            iteration_statements.extend(statements)

            print(
                f"{name}: {record['seconds']:.2f}s "
                f"({len(statements)} statements)"
            )

        # Validate outside benchmark timing
        validation = validate_data(con, expected_rows)

        validation_results.append(validation)

        # Mark locally validated records
        for record in iteration_results:
            record["validation_status"] = "PASS"

        for statement in iteration_statements:
            statement["validation_status"] = "PASS"

        raw_results.extend(iteration_results)
        statement_results.extend(iteration_statements)

    return {
        "validation": validation_results,
        "raw_results": raw_results,
        "statement_results": statement_results
    }



# ---------- Compare results and export charts ----------
def compare():
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    colours = {
        "snowflake": "#2a78d6",
        "databricks": "#eb6834"
    }

    results = {}

    # Read benchmark results
    for platform in colours:
        with open(f"results_{platform}.csv") as f:
            results[platform] = {
                r["test"]: r for r in csv.DictReader(f)
            }

    tests = list(results["snowflake"])
    names = [t.replace("_", " ").capitalize() for t in tests]

    # Create time and cost comparison charts
    fig = make_subplots(
        rows=2,
        cols=len(tests),
        vertical_spacing=0.2,
        subplot_titles=(
            [f"{n}: time" for n in names]
            + [f"{n}: estimated cost" for n in names]
        )
    )

    for row, (column, label) in enumerate(
        [("seconds", "%{y:.1f}s"),
         ("cost_usd", "$%{y:.4f}")],
        start=1
    ):
        for col, test_name in enumerate(tests, start=1):

            values = [
                float(results[p][test_name][column])
                for p in colours
            ]

            fig.add_bar(
                x=[p.title() for p in colours],
                y=values,
                width=0.5,
                marker_color=list(colours.values()),
                texttemplate=label,
                textposition="outside",
                cliponaxis=False,
                hovertemplate="%{x}: " + label + "<extra></extra>",
                row=row,
                col=col
            )

    # Apply chart styling
    fig.update_yaxes(
        visible=False,
        rangemode="tozero"
    )

    fig.update_layout(
        title="Snowflake vs Databricks: lower is better",
        template="plotly_white",
        showlegend=False,
        height=750,
        margin_t=120
    )

    # Export interactive HTML chart
    fig.write_html("comparison.html")

    # Export high-resolution PNG for GitHub README
    fig.write_image(
        "results_chart.png",
        width=1800,
        height=900,
        scale=2
    )

    print("Saved comparison.html and results_chart.png")
# Support standalone benchmark commands
if __name__ == "__main__":

    from uuid import uuid4

    action = sys.argv[1]

    if action == "compare":
        compare()

    elif action == "setup":
        setup(sys.argv[2])

    elif action == "test":
        results = test(sys.argv[2], str(uuid4()))

        print("\nStandalone validation passed.")
        print("Run run_all.py to publish cross-platform results.")

    else:
        raise ValueError(f"Unknown action: {action}")