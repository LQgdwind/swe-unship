from test_sweflip_support import retired


def test_retired_reference_prefix():
    retired(0)


def test_retired_schematic_value():
    retired(1)


def test_retired_symbol_assignment():
    retired(2)


def test_retired_eda_footprint_assignment():
    retired(3)


def test_retired_bom_exclusion():
    retired(4)


def test_retired_board_exclusion():
    retired(5)


def test_retired_simulation_exclusion():
    retired(6)
