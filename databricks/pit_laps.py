# Databricks notebook source
# Runs the pit-lap model on every race in silver and saves one row per stop.
from collections import defaultdict

from pit_model import score_stops


def by_race(table):
    """Read a silver table as {session_key: rows}. A season is small enough for plain Python."""
    races = defaultdict(list)
    for row in spark.table(f"workspace.silver.{table}").collect():
        races[row.session_key].append(row.asDict())
    return races


laps, stints = by_race("laps"), by_race("stints")
pit_stops, track_status = by_race("pit_stops"), by_race("track_status")
rows = [
    {"session_key": race, **stop}
    for race in sorted(laps)
    for stop in score_stops(laps[race], stints[race], pit_stops[race], track_status[race])
]
spark.createDataFrame(
    rows,
    """session_key int, driver_number int, stop_number int, from_compound string, to_compound string,
    actual_lap int, not_scored_because string, best_lap int, best_lap_low double, best_lap_high double,
    seconds_lost double, seconds_lost_low double, seconds_lost_high double""",
).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("workspace.silver.pit_lap_estimates")

dbutils.notebook.exit(str(len(rows)))
