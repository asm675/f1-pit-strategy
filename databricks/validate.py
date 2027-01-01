# Databricks notebook source
# Checks every loaded race and records whether it can be used in the analysis.
import json
from collections import Counter

from race_checks import ENDPOINTS, check_race
from silver_rows import by_race

laps, stints = by_race(spark, "laps"), by_race(spark, "stints")
pit_stops, track_status = by_race(spark, "pit_stops"), by_race(spark, "track_status")

# which races each endpoint has rows for, read from bronze because silver has no race_control table
received = {}
meetings = {row.meeting_key for row in spark.table("workspace.bronze.meetings").select("meeting_key").collect()}
for endpoint in ENDPOINTS:
    if endpoint == "meetings":
        sessions = spark.table("workspace.bronze.sessions").select("session_key", "meeting_key").collect()
        received[endpoint] = {int(row.session_key) for row in sessions if row.meeting_key in meetings}
    else:
        keys = spark.table(f"workspace.bronze.{endpoint}").select("session_key").distinct().collect()
        received[endpoint] = {int(row.session_key) for row in keys}

circuits = {row.session_key: row.circuit_short_name for row in spark.table("workspace.silver.sessions").collect()}

rows = []
for race in sorted(set().union(*received.values())):
    arrived = [endpoint for endpoint in ENDPOINTS if race in received[endpoint]]
    checks = check_race(
        arrived, laps[race], stints[race], pit_stops[race], track_status[race], circuits.get(race)
    )
    rows.append({"session_key": race, **checks})
spark.createDataFrame(
    rows,
    """session_key int, data_quality_status string, race_conditions string, analytics_eligible boolean,
    exclusion_reason string, laps_present double, stops_matched double""",
).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("workspace.silver.race_checks")

dbutils.notebook.exit(json.dumps(Counter(row["exclusion_reason"] or "eligible" for row in rows)))
