# Databricks notebook source
# Runs the pit-lap model on every eligible race and saves one row per stop.
from pit_model import score_stops
from silver_rows import by_race

laps, stints = by_race(spark, "laps"), by_race(spark, "stints")
pit_stops, track_status = by_race(spark, "pit_stops"), by_race(spark, "track_status")
checks = spark.table("workspace.silver.race_checks").where("status = 'eligible'")
rows = [
    {"session_key": race, **stop}
    for race in sorted(row.session_key for row in checks.collect())
    for stop in score_stops(laps[race], stints[race], pit_stops[race], track_status[race])
]
spark.createDataFrame(
    rows,
    """session_key int, driver_number int, stop_number int, from_compound string, to_compound string,
    actual_lap int, not_scored_because string, best_lap int, best_lap_low double, best_lap_high double,
    seconds_lost double, seconds_lost_low double, seconds_lost_high double""",
).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("workspace.silver.pit_lap_estimates")

dbutils.notebook.exit(str(len(rows)))
