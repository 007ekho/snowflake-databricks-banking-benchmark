# Validate transaction integrity, financial reconciliation
# and cumulative account balances.


def validate_data(con, expected_rows):
    """Validate transactions and daily balances."""

    query = """
    WITH transaction_checks AS (
        SELECT
            COUNT(*) AS total_rows,
            COUNT(DISTINCT txn_id) AS unique_rows,
            SUM(amount) AS total_amount,
            MAX(
                CASE WHEN status = 'POSTED'
                THEN txn_date END
            ) AS latest_transaction_date,
            SUM(
                CASE
                    WHEN status = 'POSTED' THEN
                        CASE
                            WHEN txn_type IN ('SALARY', 'TRANSFER_IN')
                            THEN amount
                            ELSE -amount
                        END
                    ELSE 0
                END
            ) AS expected_total
        FROM transactions
    ),
    balance_checks AS (
        SELECT
            MAX(txn_date) AS latest_balance_date,
            SUM(day_total) AS actual_total
        FROM daily_balance
    ),
    balance_validation AS (
        SELECT
            account_id,
            txn_date,
            day_total,
            running_balance,
            LAG(running_balance, 1, 0) OVER (
                PARTITION BY account_id
                ORDER BY txn_date
            ) AS previous_balance
        FROM daily_balance
    ),
    running_balance_checks AS (
        SELECT
            COUNT(*) AS invalid_running_balances
        FROM balance_validation
        WHERE running_balance IS NULL
           OR day_total IS NULL
           OR previous_balance IS NULL
           OR running_balance <> previous_balance + day_total
    )
    SELECT
        total_rows,
        unique_rows,
        total_amount,
        latest_transaction_date,
        latest_balance_date,
        expected_total,
        actual_total,
        invalid_running_balances
    FROM transaction_checks
    CROSS JOIN balance_checks
    CROSS JOIN running_balance_checks
    """

    cursor = con.cursor()

    try:
        cursor.execute(query)
        result = cursor.fetchone()
    finally:
        cursor.close()

    (
        total_rows,
        unique_rows,
        total_amount,
        transaction_date,
        balance_date,
        expected_total,
        actual_total,
        invalid_running_balances
    ) = result

    # Normalise platform date formats
    transaction_date = (
        str(transaction_date)[:10] if transaction_date else None
    )

    balance_date = (
        str(balance_date)[:10] if balance_date else None
    )

    # Evaluate validation rules
    checks = {
        "Row count": total_rows == expected_rows,
        "Transaction uniqueness": total_rows == unique_rows,
        "Balance freshness": (
            transaction_date is not None
            and transaction_date == balance_date
        ),
        "Financial reconciliation": (
            expected_total is not None
            and actual_total is not None
            and expected_total == actual_total
        ),
        "Running balance integrity": (
            invalid_running_balances == 0
        )
    }

    print("\n--- Data Validation ---")

    for name, passed in checks.items():
        print(f"{name}: {'PASS' if passed else 'FAIL'}")

    # Stop execution when validation fails
    failures = [
        name for name, passed in checks.items()
        if not passed
    ]

    if failures:
        raise ValueError(
            "Validation failed: " + ", ".join(failures)
            + f". Invalid running balances: {invalid_running_balances}"
        )

    # Return metrics for cross-platform comparison
    return {
        "total_rows": total_rows,
        "unique_rows": unique_rows,
        "total_amount": total_amount,
        "latest_transaction_date": transaction_date,
        "latest_balance_date": balance_date,
        "expected_total": expected_total,
        "actual_total": actual_total,
        "invalid_running_balances": invalid_running_balances
    }



# Verify Snowflake warehouse configuration before benchmarking
def validate_snowflake_warehouse(con):

    cursor = con.cursor()

    try:
        cursor.execute(
            "SHOW WAREHOUSES LIKE 'BANK_WH_GEN2'"
        )

        columns = [
            column[0].lower()
            for column in cursor.description
        ]

        warehouses = [
            dict(zip(columns, row))
            for row in cursor.fetchall()
        ]

    finally:
        cursor.close()

    warehouse = next(
        (
            wh for wh in warehouses
            if wh["name"] == "BANK_WH_GEN2"
        ),
        None
    )

    if warehouse is None:
        raise ValueError("BANK_WH_GEN2 warehouse not found.")

    expected = {
        "type": "STANDARD",
        "size": "X-Small",
        "generation": "2",
        "auto_suspend": "60"
    }

    print("\n--- Snowflake Warehouse Validation ---")

    failures = []

    for key, expected_value in expected.items():

        actual_value = str(warehouse.get(key))

        passed = (
            actual_value.upper() == expected_value.upper()
        )

        print(
            f"{key}: {actual_value} "
            f"[{'PASS' if passed else 'FAIL'}]"
        )

        if not passed:
            failures.append(
                f"{key}: expected {expected_value}, "
                f"received {actual_value}"
            )

    if failures:
        raise ValueError(
            "Warehouse configuration mismatch: "
            + "; ".join(failures)
        )

    print("Warehouse configuration validation: PASS")

    return warehouse