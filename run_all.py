# Orchestrate benchmark execution and cross-platform validation

import sys
import webbrowser
from pathlib import Path

from bank_test import connect, run, setup, test, compare

PLATFORMS = ["snowflake", "databricks"]


# Validate initial dataset
def data_total(platform):
    con = connect(platform)

    try:
        query = """
        SELECT COUNT(*), SUM(amount)
        FROM raw_transactions
        """
        return tuple(run(con, query)[0])
    finally:
        con.close()


# Compare validation metrics across platforms
def compare_validation(results):
    snowflake = results["snowflake"]
    databricks = results["databricks"]

    if len(snowflake) != len(databricks):
        raise ValueError("Benchmark run counts do not match.")

    for number, (sf, db) in enumerate(
        zip(snowflake, databricks), start=1
    ):
        print(f"\n--- Cross-platform validation: Run {number} ---")

        for key in sf:
            if sf[key] != db[key]:
                raise ValueError(
                    f"Validation failed for {key}: "
                    f"Snowflake={sf[key]}, Databricks={db[key]}"
                )

        print("Cross-platform consistency: PASS")


# Execute benchmark
def main():
    for platform in PLATFORMS:
        print(f"\n=== Setup: {platform} ===")
        setup(platform)

    totals = [data_total(platform) for platform in PLATFORMS]

    if totals[0] != totals[1]:
        sys.exit(f"Stopped: initial data mismatch. {totals}")

    print("\nInitial data validation: PASS")

    results = {}

    for platform in PLATFORMS:
        print(f"\n=== Test: {platform} ===")
        results[platform] = test(platform)

    # Stop chart generation if validation fails
    compare_validation(results)

    print("\nAll validation checks passed.")

    compare()

    webbrowser.open(Path("comparison.html").resolve().as_uri())


if __name__ == "__main__":
    main()