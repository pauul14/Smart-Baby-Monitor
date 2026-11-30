"""tools/hw/check_main_log.py on a SYNTHETIC log (not hardware evidence)."""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
FIX = ROOT / "tests" / "tools" / "fixtures" / "SYNTHETIC_main_log.txt"


def run(path):
    return subprocess.run([sys.executable, str(ROOT / "tools" / "hw" / "check_main_log.py"), str(path)],
                          capture_output=True, text=True)


def test_synthetic_good_log_passes():
    r = run(FIX)
    assert r.returncode == 0, r.stdout


def test_truncated_line_fails(tmp_path):
    p = tmp_path / "t.log"
    p.write_text(FIX.read_text().replace("audio_dma_err=0\n", "audio_dm~\n", 1))
    r = run(p)
    assert r.returncode == 1 and "no_truncated_lines: FAIL" in r.stdout


def test_lines_before_main_boot_are_ignored(tmp_path):
    p = tmp_path / "t.log"
    pre = "t	[ 3795000] #PROOF,uptime_ms=3795000,heap_free=4~" + chr(10)
    p.write_text(pre + FIX.read_text())
    r = run(p)
    assert r.returncode == 0, r.stdout
