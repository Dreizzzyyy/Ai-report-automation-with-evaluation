from src.flag_rules import flags_for_sale


def test_reconstructed_total_has_recovery_flag():
    flags = flags_for_sale(rating=6.1, total_units=1325625, total_recovered=1)
    assert "total_recovered" in flags

def test_unrecovered_total_has_no_recovery_flag():
    flags = flags_for_sale(rating=6.1, total_units=1325625, total_recovered=0)
    assert "total_recovered" not in flags    