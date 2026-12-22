"""0.2.32: the .sumoserve tiers on Intel Arc run on the main `sumoserve`'s Q4S path, built and checked on Battlemage only (Arc Pro B70; the Windows SYCL package holds GPU code for
bmg-g31 alone).  A PC whose Intel cards are known and none is a B-series card (an Arc A-series, Alchemist) is not offered the tiers and setup refuses one with a plain reason;
the UD GGUF builds stay.  An unreadable card list keeps the offer, every other backend is untouched.

    python -m pytest tools/test_qwen4_intel_tier_cards.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE.parent))
from sumoserve_control import qwen4_family as F  # noqa: E402


def cards(*archs):
    return mock.patch.object(F, "intel_card_archs", return_value=list(archs))


class IntelTierCards(unittest.TestCase):
    def test_the_reason(self):
        self.assertIsNone(F.intel_tier_hidden("sycl", ["bmg-g31"]))
        self.assertIsNone(F.intel_tier_hidden("sycl", ["bmg-g21"]))
        self.assertIsNone(F.intel_tier_hidden("sycl", ["acm-g10", "bmg-g31"]))             # a B-series card in the PC: offered
        self.assertIsNone(F.intel_tier_hidden("sycl", []))                                  # the card list could not be read: as before
        why = F.intel_tier_hidden("sycl", ["acm-g10"])
        self.assertIn("Intel Arc B-series", why)
        self.assertIn("Arc A-series", why)
        self.assertIn("UD-Q4_K_XL", why)
        self.assertNotIn("q4", why.replace("UD-Q4_K_XL", "").lower())                    # no geometry or component name in the sentence
        self.assertIn("Intel graphics", F.intel_tier_hidden("sycl", ["intel-other"]))
        for be in ("cuda", "hip", "metal", None):
            self.assertIsNone(F.intel_tier_hidden(be, ["acm-g10"]), be)

    def test_the_offer(self):
        with cards("acm-g11"):
            off = F.offered_builds("sycl")
            self.assertFalse(set(F.BUILDS) & set(off), "no tier on an Arc A-series card")
            self.assertIn("UD-Q4_K_XL", off)
            self.assertEqual(F.default_build_for("sycl"), "UD-Q4_K_XL")
        with cards("bmg-g31"):
            self.assertEqual(F.offered_builds("sycl")[-3:], tuple(F.BUILDS))
        with cards():
            self.assertEqual(F.offered_builds("sycl")[-3:], tuple(F.BUILDS))
        with cards("acm-g10"):
            self.assertEqual(F.offered_builds("cuda")[:3], tuple(F.BUILDS))                  # NVIDIA does not look at Intel cards

if __name__ == "__main__":
    unittest.main()
