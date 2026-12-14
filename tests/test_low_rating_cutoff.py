from src.flag_rules import flags_for_sale


def test_rating_at_cutoff_has_no_low_rating_flag():
    flags = flags_for_sale(rating=4.5, total_units=10000, total_recovered=0)
    assert "low_rating" not in flags

def test_rating_below_cutoff_has_low_rating_flag():
    flags = flags_for_sale(rating=4.4, total_units=10000, total_recovered=0)
    assert "low_rating" in flags

def test_missing_rating_has_no_low_rating_flag():
    flags = flags_for_sale(rating=None, total_units=10000, total_recovered=0)
    assert "low_rating" not in flags