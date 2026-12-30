# Databricks notebook source
# Rebuilds the silver tables from bronze: correct types, one row per key.
# A full rebuild is safe to rerun and quick at this size (tens of thousands of rows a season).
import json
from collections import defaultdict

from pyspark.sql import Window
from pyspark.sql import functions as F
from track_status import track_periods

spark.sql("CREATE SCHEMA IF NOT EXISTS workspace.silver")

# silver table: (bronze table, columns that identify a row, column types)
TABLES = {
    "sessions": (
        "sessions",
        ["session_key"],
        """session_key int, meeting_key int, year int, circuit_key int, circuit_short_name string,
        country_name string, location string, date_start timestamp""",
    ),
    "meetings": ("meetings", ["meeting_key"], "meeting_key int, meeting_name string"),
    "drivers": (
        "drivers",
        ["session_key", "driver_number"],
        """session_key int, driver_number int, full_name string, name_acronym string,
        team_name string, team_colour string""",
    ),
    "laps": (
        "laps",
        ["session_key", "driver_number", "lap_number"],
        """session_key int, driver_number int, lap_number int, date_start timestamp,
        lap_duration double, is_pit_out_lap boolean""",
    ),
    "stints": (
        "stints",
        ["session_key", "driver_number", "stint_number"],
        """session_key int, driver_number int, stint_number int, lap_start int, lap_end int,
        compound string, tyre_age_at_start int""",
    ),
    "pit_stops": (
        "pit",
        ["session_key", "driver_number", "lap_number"],
        """session_key int, driver_number int, lap_number int, date timestamp,
        lane_duration double, stop_duration double""",
    ),
    "weather": (
        "weather",
        ["session_key", "date"],
        "session_key int, date timestamp, air_temperature double, track_temperature double, rainfall int",
    ),
}


def typed(bronze_table, columns):
    """Read a bronze table with each column converted to its silver type."""
    pairs = [column.split() for column in columns.split(",")]
    return spark.table(f"workspace.bronze.{bronze_table}").select(
        *[F.col(name).cast(kind) for name, kind in pairs], "loaded_at"
    )


def write(rows, table):
    rows.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"workspace.silver.{table}")


for table, (bronze_table, key, columns) in TABLES.items():
    # if a race was loaded more than once, keep the latest copy of each row
    latest = Window.partitionBy(*key).orderBy(F.col("loaded_at").desc())
    rows = typed(bronze_table, columns).withColumn("copy", F.row_number().over(latest))
    write(rows.where("copy = 1").drop("copy", "loaded_at"), table)

# a few hundred messages a race, so plain Python can work through them in order
messages = defaultdict(list)
columns = "session_key int, date timestamp, lap_number int, flag string, scope string, sector int, message string"
for row in typed("race_control", columns).drop("loaded_at").distinct().collect():
    messages[row.session_key].append(row.asDict())
periods = [{"session_key": key, **period} for key, race in messages.items() for period in track_periods(race)]
write(
    spark.createDataFrame(
        periods,
        """session_key int, status string, sector int, started_at timestamp, ended_at timestamp,
        lap_start int, lap_end int""",
    ),
    "track_status",
)

counts = {table: spark.table(f"workspace.silver.{table}").count() for table in [*TABLES, "track_status"]}
dbutils.notebook.exit(json.dumps(counts))
