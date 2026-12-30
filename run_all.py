import sys, webbrowser
from pathlib import Path
from bank_test import connect, run, setup, test, compare

PLATFORMS = ["snowflake", "databricks"]

def data_total(platform):
    query = "SELECT COUNT(*), SUM(amount) FROM raw_transactions"
    return tuple(run(connect(platform), query)[0])

def main():
    for platform in PLATFORMS:
        print(f"\n=== Setup: {platform} ===")
        setup(platform)

    totals = [data_total(platform) for platform in PLATFORMS]
    if totals[0] != totals[1]:
        sys.exit(f"Stopped: the data does not match. {totals}")

    for platform in PLATFORMS:
        print(f"\n=== Test: {platform} ===")
        test(platform)

    compare()
    webbrowser.open(Path("comparison.html").resolve().as_uri())

if __name__ == "__main__":
    main()