"""check_layer_rules allow-list: `supply <net>` declares a rail the name pattern and the frozen classes miss.

Run: python test_layer_rules_allow.py (standard library only, no board file).
"""
import os
import tempfile
import unittest

import check_layer_rules as C


def allow(text):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(text)
    try:
        return C.read_allow(f.name)
    finally:
        os.remove(f.name)


class SupplyLine(unittest.TestCase):
    def test_declared_supply_is_a_rail(self):
        r = allow("supply QW_3V3  # class added after gate A (cs_probe)\nsignal VBUS_DET\n")
        m = C.supply_matcher(None, use_classes=False, signals=C.signals_of(r), supplies=C.supplies_of(r))
        self.assertTrue(m("QW_3V3"))
        self.assertTrue(m("/QW_3V3"))
        self.assertFalse(m("I2C_SDA"))
        self.assertFalse(C.supply_matcher(None, use_classes=False)("QW_3V3"))     # the name pattern alone misses it

    def test_supply_takes_a_net_not_a_uuid(self):
        with self.assertRaises(ValueError):
            allow("supply uuid:1234\n")

    def test_supply_approves_nothing_on_a_plane(self):
        r = allow("supply QW_3V3\n")
        self.assertIsNone(C.allowed({"layer": "In4.Cu", "net": "QW_3V3", "uuid": "u"}, r))


if __name__ == "__main__":
    unittest.main()
