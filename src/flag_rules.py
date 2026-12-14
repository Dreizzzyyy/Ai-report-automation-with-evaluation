def flags_for_sale(rating, total_units, total_recovered):
    flags = []

    if rating is not None and rating < 4.5:
        flags.append("low_rating")

    if total_units is not None and total_units >= 9518250:
        flags.append("high_total")

    if total_recovered == 1:
        flags.append("total_recovered")

    return flags