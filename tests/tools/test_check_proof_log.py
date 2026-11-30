"""Unit tests for tools/hw/check_proof_log.py using SYNTHETIC logs (not hardware evidence)."""
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "hw"))
import check_proof_log as cpl  # noqa: E402

FIX = ROOT / "tests" / "tools" / "fixtures" / "SYNTHETIC_proof_log.txt"


class ProofLogTests(unittest.TestCase):
    def test_good_synthetic_log_passes(self):
        r = cpl.evaluate(FIX)
        self.assertTrue(r["pass"], r["checks"])

    def _variant(self, transform):
        text = transform(FIX.read_text(encoding="utf-8"))
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8") as f:
            f.write(text)
        return cpl.evaluate(f.name)

    def test_fatal_line_fails(self):
        r = self._variant(lambda t: t + "x\t#FATAL,hardfault\n")
        self.assertFalse(r["checks"]["P7_no_fatal"])
        self.assertFalse(r["pass"])

    def test_period_out_of_tolerance_fails(self):
        r = self._variant(lambda t: t.replace("period_us_max=500012", "period_us_max=503500"))
        self.assertFalse(r["checks"]["P4_period_within_2ms"])

    def test_restart_detected(self):
        r = self._variant(lambda t: t + "x\t#PROOF,uptime_ms=10,blinks=1,period_us_min=0,period_us_avg=0,period_us_max=0,late_us_max=0,"
                                        "load_bursts=1,hwm_blink=180,hwm_report=400,hwm_load=200,heap_free=1,heap_min=1\n")
        self.assertFalse(r["checks"]["P3_reports_and_no_restart"])

    def test_truncated_line_fails(self):
        r = self._variant(lambda t: t.replace("heap_free=40000,heap_min=39000", "heap_free=40000,h~", 1))
        self.assertFalse(r["checks"]["P8_no_truncated_lines"])
        self.assertFalse(r["pass"])

    def test_missing_clock_banner_is_unknown_not_pass(self):
        r = self._variant(lambda t: "\n".join(l for l in t.splitlines() if "#CLOCK" not in l))
        self.assertIsNone(r["checks"]["P2_sysclk_168MHz"])
        self.assertFalse(r["pass"])


if __name__ == "__main__":
    unittest.main()
