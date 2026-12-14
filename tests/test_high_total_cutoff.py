from src.flag_rules import flags_for_sale


def test_amount_at_cutoff_has_high_total_flag():
    flags = flags_for_sale(rating=None, total_units=9518250, total_recovered=0)
    assert "high_total" in flags

def test_amount_just_below_cutoff_has_no_high_total_flag():
    flags = flags_for_sale(rating=None, total_units=9518249, total_recovered=0)
    assert "high_total" not in flags