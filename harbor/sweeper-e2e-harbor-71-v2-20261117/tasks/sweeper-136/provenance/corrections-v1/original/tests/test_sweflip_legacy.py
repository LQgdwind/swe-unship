from test_sweflip_support import historical


def test_old_reference_prefix():
    historical(0)


def test_old_schematic_value():
    historical(1)


def test_old_symbol_assignment():
    historical(2)


def test_old_eda_footprint_assignment():
    historical(3)


def test_old_bom_exclusion():
    historical(4)


def test_old_board_exclusion():
    historical(5)


def test_old_simulation_exclusion():
    historical(6)
