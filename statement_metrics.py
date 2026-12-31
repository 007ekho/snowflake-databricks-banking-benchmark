# Capture individual SQL statement execution metrics

import time
from datetime import datetime, timezone


def measure_statement(
    con,
    query,
    platform,
    benchmark_id,
    run_number,
    workload,
    statement_name,
    user_id=None
):
    cursor = con.cursor()

    try:
        timestamp = datetime.now(timezone.utc).isoformat()

        start = time.perf_counter()

        cursor.execute(query)
        cursor.fetchall()

        seconds = time.perf_counter() - start

        # Capture query identifiers where available
        query_id = getattr(cursor, "sfqid", None)

        if query_id is None:
            query_id = getattr(cursor, "query_id", None)

        return {
            "benchmark_id": benchmark_id,
            "platform": platform,
            "run_number": run_number,
            "workload": workload,
            "statement_name": statement_name,
            "user_id": user_id,
            "execution_timestamp": timestamp,
            "seconds": seconds,
            "query_id": query_id
        }

    finally:
        cursor.close()