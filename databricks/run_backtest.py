# Databricks notebook source
# Records how well the lap time model predicts hidden stints in every eligible race.
import json

from backtest import backtest
from pit_model import align_stints
from silver_rows import by_race

laps, stints = by_race(spark, "laps"), by_race(spark, "stints")
pit_stops, track_status = by_race(spark, "pit_stops"), by_race(spark, "track_status")
checks = spark.table("workspace.silver.race_checks").where("analytics_eligible")
rows = [
    {"session_key": race, **backtest(laps[race], align_stints(stints[race], pit_stops[race]), track_status[race])}
    for race in sorted(row.session_key for row in checks.collect())
]
spark.createDataFrame(
    rows,
    """session_key int, stints_tested int, laps_tested int, model_mae double, model_rmse double,
    no_wear_mae double, no_wear_rmse double, constant_mae double, constant_rmse double""",
).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("workspace.silver.model_backtest")

laps_tested = sum(row["laps_tested"] for row in rows)
dbutils.notebook.exit(json.dumps({"races": len(rows), "laps_tested": laps_tested}))
