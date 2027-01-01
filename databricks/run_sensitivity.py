# Databricks notebook source
# Saves each scored stop's best lap and time lost under every version of the model.
from collections import defaultdict

from sensitivity import compare_versions
from silver_rows import by_race

laps, stints = by_race(spark, "laps"), by_race(spark, "stints")
pit_stops, track_status = by_race(spark, "pit_stops"), by_race(spark, "track_status")
scored = defaultdict(list)
for race, stops in by_race(spark, "pit_lap_estimates").items():
    scored[race] = [stop for stop in stops if stop["not_scored_because"] is None]
rows = [
    {"session_key": race, **row}
    for race in sorted(scored)
    for row in compare_versions(laps[race], stints[race], pit_stops[race], track_status[race], scored[race])
]
spark.createDataFrame(
    rows,
    """session_key int, version string, driver_number int, stop_number int, best_lap int, seconds_lost double""",
).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("workspace.silver.model_sensitivity")

dbutils.notebook.exit(str(len(rows)))
