"""#ID parsing with and without the buz= field (synthetic log lines)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools" / "hw"))
import session_common as sc  # noqa: E402

BASE = "#ID,fw=bm-main,ver=0.3.0,build=Nov 19 2026 01:00:00,boot_id=7,model=cry-46d8323100,thr=0.88,feat=BMFEAT1,dump=1,net=1"


class _Log:
    def __init__(self, lines):
        self.lines = lines

    def since(self, t0, tag):
        return [l for l in self.lines if tag in l]


def test_buz_field_parsed_and_checked():
    got = sc.require_identity(_Log([BASE + ",buz=muted"]), 0, {"dump": 1, "net": 1, "buz": "muted"}, wait_s=0)
    assert got["buz"] == "muted"
    import pytest
    with pytest.raises(SystemExit):
        sc.require_identity(_Log([BASE + ",buz=on"]), 0, {"buz": "muted"}, wait_s=0)


def test_older_id_without_buz_still_parses():
    got = sc.require_identity(_Log([BASE]), 0, {"fw": "bm-main"}, wait_s=0)
    assert got["buz"] is None
