from collections import defaultdict


def by_race(spark, table):
    """Read a silver table as {session_key: rows}. A season is small enough for plain Python."""
    races = defaultdict(list)
    for row in spark.table(f"workspace.silver.{table}").collect():
        races[row.session_key].append(row.asDict())
    return races
