"""Synthetic controls for the material evidence parser. No phone data."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from pagani_result import material_evidence


def chart(index, ms, fence):
    # Row zero is the unfiltered edge. Only the light and glass rows soften.
    rows = [
        f"PKX-CHART id={index} ms={ms} sw=405 sh=880 glass=1 reduce=0 contrast=0",
        f"PKX-CARD i={index} t={ms * 1000 + 10000} f={fence} seen=101 n=100 move=95 "
        "us=2500000 p=25,50 l=50,10 g=1250 q=5",
        f"PKX-BAND i={index} r=0 s=255 a=0 b=255 w=2 m=110 x=0",
        f"PKX-BAND i={index} r=1 s=35 a=120 b=200 w=50 m=160 x=1",
        f"PKX-BAND i={index} r=2 s=50 a=40 b=90 w=2 m=60 x=0",
        f"PKX-BAND i={index} r=3 s=20 a=50 b=210 w=65 m=120 x=1",
    ]
    return "\n".join(rows) + "\n"


class MaterialControls(unittest.TestCase):
    first = chart(1, 10000, 100)
    both = first + chart(2, 40000, 200)

    def result(self, text, stable=True, native=True, errors=()):
        gpu = dict(native_compositor_verified=native, metal_errors=errors)
        return material_evidence(text, stable, gpu)["repeatable_softening"]

    def test_tint_alone_is_insufficient(self):
        self.assertEqual(self.result(self.both), ["light", "glass"])
        self.assertEqual(self.result(self.both.replace("glass=1", "glass=0")), ["light"])
        self.assertEqual(self.result(self.both.replace("w=65", "w=2")), ["light"])

    def test_repeated_independent_measurements(self):
        for trace in (self.first, self.first * 2, self.first + chart(2, 12000, 200),
                      self.first + chart(2, 40000, 100), self.both.replace("s=255", "s=0"),
                      self.both.replace("reduce=0", "reduce=1"), self.both[:-1]):
            self.assertEqual(self.result(trace), [])

    def test_incomplete_gpu_evidence(self):
        self.assertEqual(self.result(self.both, stable=False), [])
        self.assertEqual(self.result(self.both, native=False), [])
        self.assertEqual(self.result(self.both, errors=["error"]), [])


if __name__ == "__main__":
    unittest.main()
