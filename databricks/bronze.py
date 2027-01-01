# Databricks notebook source
# Loads new raw JSON files from the volume into one bronze table per endpoint, and logs every file.
import json
from datetime import UTC, datetime
from pathlib import Path

from pyspark.errors import PySparkException
from pyspark.sql.functions import col, current_timestamp
from run_log import RUN_LOG_COLUMNS, log_entry, read_records

RAW = "/Volumes/workspace/bronze/raw"
ENDPOINTS = ["meetings", "sessions", "drivers", "laps", "stints", "pit", "weather", "race_control"]

dbutils.widgets.text("run_id", "manual")
run_id = dbutils.widgets.get("run_id")


def load(endpoint, table):
    # The checkpoint remembers which files are loaded, so a rerun adds nothing.
    checkpoint = f"{RAW}/_checkpoints/{endpoint}"
    (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "json")
        .option("cloudFiles.schemaLocation", checkpoint)
        # Stop with an error if OpenF1 adds a field, rather than silently changing the table.
        # To accept one, run twice with addNewColumns here and mergeSchema on the write, then change back.
        .option("cloudFiles.schemaEvolutionMode", "failOnNewColumns")
        # Each file is one JSON array, not one record per line.
        .option("multiLine", "true")
        .load(f"{RAW}/{endpoint}")
        .select("*", col("_metadata.file_name").alias("source_file"), current_timestamp().alias("loaded_at"))
        .writeStream.option("checkpointLocation", checkpoint)
        .trigger(availableNow=True)
        .toTable(table)
        .awaitTermination()
    )


def rows_by_file(table):
    if not spark.catalog.tableExists(table):
        return {}
    return {row["source_file"]: row["count"] for row in spark.table(table).groupBy("source_file").count().collect()}


log, problems, counts = [], [], {}
for endpoint in ENDPOINTS:
    table = f"workspace.bronze.{endpoint}"
    started_at = datetime.now(UTC)
    already_loaded = rows_by_file(table)
    new_files = {
        path: read_records(path)
        for path in sorted(Path(RAW, endpoint).iterdir())
        if path.name not in already_loaded
    }
    error = None
    if None in new_files.values():
        # Auto Loader would load a broken file as empty rows, so don't start.
        error = "not loaded because another file in this folder is not valid"
    else:
        try:
            load(endpoint, table)
        except PySparkException as failure:  # log it, try the other endpoints, then fail the job below
            error = str(failure)[:1000]
    rows = rows_by_file(table)
    counts[endpoint] = sum(rows.values())
    times = {"run_id": run_id, "started_at": started_at, "completed_at": datetime.now(UTC)}
    entries = [
        {**times, **log_entry(path, records, rows.get(path.name, 0), error)}
        for path, records in new_files.items()
    ]
    log += entries
    failed = [entry for entry in entries if entry["status"] == "failed"]
    if error or failed:
        problems.append(f"{endpoint}: {failed[0]['error_message'] if failed else error}")

if log:
    spark.createDataFrame(log, RUN_LOG_COLUMNS).write.mode("append").saveAsTable("workspace.bronze.run_log")
if problems:
    raise RuntimeError("bronze load failed\n" + "\n".join(problems))

dbutils.notebook.exit(json.dumps({"files": len(log), "rows": counts}))
