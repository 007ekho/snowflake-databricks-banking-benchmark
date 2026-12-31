# Store individual executions and calculate benchmark summaries

import csv
import statistics


# Export individual benchmark executions
def save_raw_results(platform, records):
    filename = f"raw_results_{platform}.csv"

    fields = [
        "benchmark_id",
        "platform",
        "run_number",
        "workload",
        "execution_timestamp",
        "seconds",
        "cost_usd",
        "validation_status"
    ]

    with open(filename, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)

    print(f"Saved {filename}")


# Calculate and export median execution results
def save_summary_results(platform, records, hourly_rate):
    filename = f"results_{platform}.csv"

    workloads = {}

    for record in records:
        name = record["workload"]

        workloads.setdefault(name, []).append(
            record["seconds"]
        )

    with open(filename, "w", newline="") as f:
        writer = csv.writer(f)

        writer.writerow([
            "test",
            "seconds",
            "cost_usd"
        ])

        for name, values in workloads.items():
            seconds = statistics.median(values)

            row = [
                name,
                round(seconds, 2),
                round(seconds / 3600 * hourly_rate, 4)
            ]

            writer.writerow(row)
            print(*row)

    print(f"Saved {filename}")


# Publish validated benchmark results
def publish_results(platform, records, hourly_rate):

    if not records:
        raise ValueError("No benchmark results available.")

    if any(
        record["validation_status"] != "PASS"
        for record in records
    ):
        raise ValueError(
            f"Cannot publish invalid {platform} results."
        )

    save_raw_results(platform, records)
    save_summary_results(platform, records, hourly_rate)




# Export individual SQL statement execution metrics
def save_statement_results(platform, records):

    filename = f"statement_results_{platform}.csv"

    fields = [
        "benchmark_id",
        "platform",
        "run_number",
        "workload",
        "statement_name",
        "user_id",
        "execution_timestamp",
        "seconds",
        "query_id",
        "validation_status"
    ]

    # Prevent invalid or empty results from being published
    if not records:
        raise ValueError("No statement results available.")

    if any(
        record["validation_status"] != "PASS"
        for record in records
    ):
        raise ValueError(
            f"Cannot publish invalid {platform} statement results."
        )

    with open(filename, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)

    print(f"Saved {filename}")