# F1 Pit Strategy Pipeline

A data pipeline that estimates how much race time Formula 1 teams lose to their pit stops: from stopping on the wrong lap, and from slow crews.

**Status:** in progress, built one race at a time starting with Suzuka 2025.

## Planned architecture

```
OpenF1 API --> Azure Function --> Azure Data Lake Storage (raw archive)
                    |
                    v
            Databricks volume --> Bronze --> Silver --> Gold (dbt) --> results page
```

## Data

Race data comes from [OpenF1](https://openf1.org), under the CC BY-NC-SA 4.0 license. This project is non-commercial and is not affiliated with Formula 1.
