# Validate transaction integrity and balance accuracy
# independently of benchmark execution timing.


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
                    WHEN status <> 'POSTED' THEN 0
                    WHEN txn_type IN ('SALARY', 'TRANSFER_IN')
                    THEN amount
                    ELSE -amount
                END
            ) AS expected_total
        FROM transactions
    ),
    balance_checks AS (
        SELECT
            MAX(txn_date) AS latest_balance_date,
            SUM(day_total) AS actual_total
        FROM daily_balance
    )
    SELECT
        total_rows,
        unique_rows,
        total_amount,
        latest_transaction_date,
        latest_balance_date,
        expected_total,
        actual_total
    FROM transaction_checks
    CROSS JOIN balance_checks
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
        actual_total
    ) = result

    # Normalise date and timestamp differences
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
        )

    # Return metrics for cross-platform comparison
    return {
        "total_rows": total_rows,
        "unique_rows": unique_rows,
        "total_amount": total_amount,
        "latest_transaction_date": transaction_date,
        "latest_balance_date": balance_date,
        "expected_total": expected_total,
        "actual_total": actual_total
    }