# Orchestrate benchmark execution, validation and reporting

import sys
import webbrowser

from pathlib import Path
from uuid import uuid4

from bank_test import connect, run, setup, test, compare, HOURLY
from reporting import publish_results, save_statement_results
from contextlib import closing
from validation import validate_snowflake_warehouse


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

    snowflake = results["snowflake"]["validation"]
    databricks = results["databricks"]["validation"]

    if not snowflake or len(snowflake) != len(databricks):
        raise ValueError("Invalid benchmark run counts.")

    for number, (sf, db) in enumerate(
        zip(snowflake, databricks), start=1
    ):

        print(f"\n--- Cross-platform validation: Run {number} ---")

        if sf.keys() != db.keys():
            raise ValueError("Validation metrics do not match.")

        for key in sf:
            if sf[key] != db[key]:
                raise ValueError(
                    f"Validation failed for {key}: "
                    f"Snowflake={sf[key]}, Databricks={db[key]}"
                )

        print("Cross-platform consistency: PASS")


# Execute the complete benchmark
def main():

    # Generate a shared benchmark identifier
    benchmark_id = str(uuid4())

    print(f"\nBenchmark ID: {benchmark_id}")

    # Verify warehouse configuration before benchmarking
    with closing(connect("snowflake")) as con:
        validate_snowflake_warehouse(con)

    # Generate synthetic datasets
    for platform in PLATFORMS:
        print(f"\n=== Setup: {platform} ===")
        setup(platform)

    # Validate initial data consistency
    totals = [
        data_total(platform)
        for platform in PLATFORMS
    ]

    if totals[0] != totals[1]:
        sys.exit(f"Stopped: initial data mismatch. {totals}")

    print("\nInitial data validation: PASS")

    results = {}

    # Execute workloads on both platforms
    for platform in PLATFORMS:
        print(f"\n=== Test: {platform} ===")

        results[platform] = test(
            platform,
            benchmark_id
        )

    # Validate before publishing results
    compare_validation(results)

    print("\nAll validation checks passed.")

    # Export raw and summarised results
    for platform in PLATFORMS:

        print(f"\n=== Reporting: {platform} ===")

        publish_results(
            platform,
            results[platform]["raw_results"],
            HOURLY[platform]
        )

                # Export individual SQL statement metrics
        save_statement_results(
            platform,
            results[platform]["statement_results"]
        )

    # Generate comparison charts
    compare()

    webbrowser.open(
        Path("comparison.html").resolve().as_uri()
    )


if __name__ == "__main__":
    main()