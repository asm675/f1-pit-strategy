# Databricks notebook source
# Loads new raw JSON files from the volume into one bronze table per endpoint.
import json

from pyspark.sql.functions import col, current_timestamp

RAW = "/Volumes/workspace/bronze/raw"
ENDPOINTS = ["meetings", "sessions", "drivers", "laps", "stints", "pit", "weather", "race_control"]

counts = {}
for endpoint in ENDPOINTS:
    # The checkpoint remembers which files are loaded, so a rerun adds nothing.
    checkpoint = f"{RAW}/_checkpoints/{endpoint}"
    table = f"workspace.bronze.{endpoint}"
    (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "json")
        .option("cloudFiles.schemaLocation", checkpoint)
        # Stop with an error if OpenF1 adds a field, rather than silently changing the table.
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
    counts[endpoint] = spark.table(table).count()

dbutils.notebook.exit(json.dumps(counts))
