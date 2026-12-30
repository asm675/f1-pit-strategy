"""Turn one race's race control messages into periods when the track was not clear."""


def track_periods(messages):
    """Return safety car, virtual safety car, red and yellow flag periods for one race.

    Messages are dicts with date, lap_number, flag, scope, sector and message.
    """
    # some messages share a timestamp, so also sort by text to get the same answer every time
    messages = sorted(messages, key=lambda m: (m["date"], m["message"]))
    periods = []
    active = {}  # sector number -> its open period, with None for the whole track

    def close(sectors, at):
        for sector in sectors:
            if sector in active:
                period = active.pop(sector)
                periods.append({**period, "ended_at": at["date"], "lap_end": at["lap_number"]})

    for m in messages:
        status = None
        if m["message"] == "SAFETY CAR DEPLOYED":
            status = "SAFETY_CAR"
        elif m["message"] == "VIRTUAL SAFETY CAR DEPLOYED":
            status = "VSC"
        elif m["flag"] == "RED":
            status = "RED"

        if status:
            close([None], m)  # a virtual safety car can turn into a full one or a red flag
            active[None] = {"status": status, "sector": None, "started_at": m["date"], "lap_start": m["lap_number"]}
        elif m["scope"] == "Sector" and m["flag"] in ("YELLOW", "DOUBLE YELLOW"):
            active.setdefault(
                m["sector"],
                {"status": "YELLOW", "sector": m["sector"], "started_at": m["date"], "lap_start": m["lap_number"]},
            )
        elif m["scope"] == "Sector" and m["flag"] == "CLEAR":
            close([m["sector"]], m)
        elif m["scope"] == "Track" and m["flag"] == "GREEN":
            # green also means "pit exit open", so it doesn't end a safety car
            close([sector for sector in active if sector is not None], m)
        elif m["scope"] == "Track" and m["flag"] in ("CLEAR", "CHEQUERED"):
            close(list(active), m)
            if m["flag"] == "CHEQUERED":
                break

    if messages:
        close(list(active), messages[-1])
    return periods
