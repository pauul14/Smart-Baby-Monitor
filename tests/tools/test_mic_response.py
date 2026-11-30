"""mic_response analysis + setup checks on SYNTHETIC #WIN / #AUDLVL / #HEALTH lines (no hardware, no audio),
plus a replay of the recorded HW-04 step E windows (evidence file) to show MR1 reproduces the recorded FAIL."""
import json
import pathlib
import sys
import types

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "hw"))
import mic_response as mr  # noqa: E402

OK_SETUP = {"S1_output_device": True, "S2_volume": True, "S3_distance": True, "S4_unchanged_unmuted_at_tone": True}
HW04_RAW = ROOT / "evidence" / "hardware" / "mic_20261119T1335Zm" / "raw_windows.json"
EP = {"name": "Speakers (Realtek(R) Audio)", "form_factor": 1, "id": "{0.0.0.00000000}.{x}", "volume_pct": 50.0,
      "volume_db": -10.51, "muted": False}


def aud_line(t, in_ac, r_ac=1.5, dc=-30.0, clip=0, lo=None, hi=None, l_ac=None, n=16384):
    lo = -int(in_ac * 3) - 1 if lo is None else lo
    hi = int(in_ac * 3) + 1 if hi is None else hi
    l_ac = in_ac if l_ac is None else l_ac
    return (f"[ {t}] #AUDLVL,t={t},n={n},in_dc={dc},in_ac={in_ac},in_min={lo},in_max={hi},in_clip={clip},"
            f"l_dc={dc},l_ac={l_ac},l_min={lo},l_max={hi},l_clip={clip},r_dc=4.0,r_ac={r_ac},r_min=-6,r_max=6,r_clip=0")


def phase(levels, acs, **kw):
    win = [mr.parse_win(f"[ {i}] #WIN,t={i},prob=0.010,level={lv},valid=1,us=4200") for i, lv in enumerate(levels)]
    aud = [mr.parse_aud(aud_line(i, ac, **kw)) for i, ac in enumerate(acs)]
    assert all(win) and all(aud)
    return {"win": win, "aud": aud}


def good():
    return {"quiet": phase([-16.0] * 19, [6.0] * 19), "tone": phase([-11.0] * 14, [240.0] * 14),
            "quiet2": phase([-16.1] * 9, [6.2] * 9), "clap": phase([-16.0, -9.0, -15.5] * 3, [6.0, 900.0, 7.0] * 3)}


def run(p, criteria="MR2", setup=OK_SETUP, hb=(0, 0), ha=(0, 0)):
    return mr.analyse(p, hb, ha, criteria=criteria, setup=setup)


def test_parse_real_line_format():
    line = ("2026-11-19T12:00:00.000+00:00\t[ 1234567] #AUDLVL,t=1234567,n=16384,in_dc=-12.5,in_ac=3.21,in_min=-15,"
            "in_max=14,in_clip=0,l_dc=-12.5,l_ac=3.21,l_min=-15,l_max=14,l_clip=0,r_dc=2.0,r_ac=0.80,r_min=-3,r_max=4,r_clip=0")
    d = mr.parse_aud(line)
    assert d["in_ac"] == 3.21 and d["r_max"] == 4 and d["n"] == 16384
    assert mr.parse_aud(line.replace(",r_clip=0", "")) is None          # truncated line rejected


@pytest.mark.parametrize("crit", ["MR1", "MR2"])
def test_good_capture_passes(crit):
    r = run(good(), crit)
    assert r["pass"], r["checks"]
    assert r["derived"]["tone_over_quiet_in_ac_db"] > 30


def test_capture_errors_fail():
    assert not run(good(), hb=(3, 0), ha=(4, 0))["checks"]["M5_no_capture_errors"]
    assert not run(good(), hb=(0, 0), ha=(0, 2))["checks"]["M5_no_capture_errors"]
    assert not run(good(), hb=None)["checks"]["M5_no_capture_errors"]     # counters must be seen


def test_flat_input_like_hw03_fails_with_diagnosis():
    p = {k: phase([-19.98] * 10, [1.2] * 10) for k in mr.PHASES}
    r = run(p)
    assert not r["pass"] and not r["checks"]["M6_input_tone_6dB_above_quiet"]
    assert any("neither slot" in d for d in r["diagnosis"])


def test_sound_on_right_slot_only_is_named_as_slot_problem():
    p = good()
    p["tone"] = phase([-19.9] * 14, [1.2] * 14, r_ac=300.0)
    p["quiet"] = phase([-19.9] * 19, [1.2] * 19, r_ac=1.5)
    r = run(p)
    assert not r["pass"] and any("RIGHT slot" in d for d in r["diagnosis"])


def test_stuck_and_saturated_and_input_mismatch_fail():
    p = good()
    p["quiet2"] = phase([-16.0] * 9, [0.0] * 9, lo=5, hi=5)
    assert not run(p)["checks"]["M9_not_stuck"]
    p = good()
    p["tone"] = phase([-6.0] * 14, [9000.0] * 14, clip=400)                  # 2.4 % clipped
    assert not run(p)["checks"]["M10_not_saturated"]
    p = good()
    p["clap"] = phase([-9.0] * 9, [900.0] * 9, clip=100)                     # 0.6 %: brief clap peaks allowed
    assert run(p)["checks"]["M10_not_saturated"]
    p = good()
    p["tone"] = phase([-11.0] * 14, [240.0] * 14, l_ac=120.0)               # classifier input != left slot
    assert not run(p)["checks"]["M8_input_equals_left_slot"]


def test_sustained_tone_level_feature_and_input_rms_must_both_respond():
    p = good()
    p["tone"] = phase([-15.9] * 14, [240.0] * 14)                           # input rises, level feature does not
    r = run(p)
    assert r["checks"]["M6_input_tone_6dB_above_quiet"] and not r["checks"]["M2_tone_level_6dB_above_quiet"]
    assert not r["pass"]


def test_missing_windows_fail():
    p = good()
    p["quiet"] = phase([-16.0] * 5, [6.0] * 5)
    assert not run(p)["checks"]["M1_quiet_measured"]


# ---- MR2: revised M3 (transient on classifier-input RMS), D1 diagnostic, M11 pairing, S1-S4 -----------------
def test_mr2_m3_uses_input_rms_and_keeps_level_as_diagnostic():
    p = good()
    p["clap"] = phase([-15.9, -15.8, -15.9] * 3, [6.0, 900.0, 7.0] * 3)     # claps in RMS, level barely moves
    r1, r2 = run(p, "MR1"), run(p, "MR2")
    assert not r1["checks"]["M3_clap_level_6dB_above_quiet"] and not r1["pass"]
    assert r2["checks"]["M3r_clap_input_ac_6dB_in_2_windows"] and r2["pass"]
    assert r2["diagnostic"]["D1_mr1_m3_rule_met"] is False
    assert r2["diagnostic"]["D1_clap_level_rise_nats"] == pytest.approx(0.2)


def test_mr2_m3_needs_two_responding_windows():
    p = good()
    p["clap"] = phase([-16.0] * 9, [6.0] * 8 + [900.0])                     # one loud window only
    r = run(p)
    assert r["derived"]["clap_windows_in_ac_6dB"] == 1 and not r["checks"]["M3r_clap_input_ac_6dB_in_2_windows"]
    assert r["checks"]["M7_input_clap_6dB_above_quiet"]


def test_mr2_pairing_by_t():
    p = good()
    p["tone"]["aud"] = p["tone"]["aud"][:-1]                                 # one #AUDLVL lost
    r = run(p)
    assert not r["checks"]["M11_win_audlvl_paired"] and r["phases"]["tone"]["unpaired_win"] == 1
    assert any("pair" in d for d in r["diagnosis"])
    p = good()
    p["clap"]["aud"][0]["t"] = 999                                           # misaligned statistics
    assert not run(p)["checks"]["M11_win_audlvl_paired"]


@pytest.mark.parametrize("missing", list(OK_SETUP))
def test_mr2_every_setup_check_is_required(missing):
    assert not run(good(), setup={**OK_SETUP, missing: False})["pass"]
    assert not run(good(), setup=None)["pass"]


def test_in_phase_excludes_straddling_windows():
    t0, t1 = 100.0, 115.0
    assert mr.in_phase(t0 + 1.2, t0, t1) and mr.in_phase(t1 + 0.05, t0, t1)
    assert not mr.in_phase(t0 + 0.6, t0, t1)                                # began before the phase
    assert not mr.in_phase(t1 + 0.5, t0, t1)                                # half after the phase


class _Log:
    def __init__(self, lines):
        self.lines = lines

    def since_t(self, t0, tag):
        return [(t, l) for t, l in self.lines if t >= t0 and tag in l]


def test_collect_keeps_only_whole_windows_with_host_time():
    lines = []
    for i in range(12):
        tt = 100.0 + 1.024 * i + 0.02
        lines += [(tt, f"[ {i}] #WIN,t={i},prob=0.010,level=-13.1,valid=1,us=4200"), (tt, aud_line(i, 76.0))]
    c = mr.collect(_Log(lines), 100.5, 106.0)      # window i covers [100.0 + 1.024 i, 101.02 + 1.024 i]
    ts = [w["t"] for w in c["win"]]
    # 1 starts at 101.02-1.02 = 100.0 < t0 (excluded); 6 ends at 106.16 > t1 + 0.1 (excluded)
    assert ts == [2, 3, 4, 5] and [x["t"] for x in c["aud"]] == [2.0, 3.0, 4.0, 5.0]
    assert all("host_t" in w for w in c["win"])


# ---- setup confirmation -------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,cm", [("40 cm", 40.0), ("40cm", 40.0), ("400 mm", 40.0), ("0.4 m", 40.0),
                                     ("15.75 in", 40.0), ("40 CM", 40.0)])
def test_distance_parsing(text, cm):
    assert mr.parse_distance_cm(text) == pytest.approx(cm, abs=0.01)


@pytest.mark.parametrize("text", ["40", "", "forty cm", "40 cm 30 cm", "40 ft", "about 40 cm", "-40 cm"])
def test_distance_without_unit_or_ambiguous_is_rejected(text):
    assert mr.parse_distance_cm(text) is None
    assert mr.check_distance(text, 40.0)[0]


def test_distance_must_match_approval():
    assert mr.check_distance("40 cm", 40.0) == (None, 40.0)
    assert mr.check_distance("41.5 cm", 40.0)[0] is None
    assert mr.check_distance("30 cm", 40.0)[0] and mr.check_distance("40 in", 40.0)[0]


def test_device_check():
    exp = "Speakers (Realtek(R) Audio)"
    assert mr.check_device(EP, "laptop speakers", exp) is None
    assert mr.check_device(EP, " Laptop Speakers ", exp) is None
    assert mr.check_device(dict(EP, name="Speakers (JBL Flip 5)"), "laptop speakers", exp)      # BT speaker
    assert mr.check_device(dict(EP, form_factor=3), "laptop speakers", exp)                     # headphones
    assert mr.check_device(EP, "yes", exp) and mr.check_device(None, "laptop speakers", exp)


def test_volume_check_rejects_missing_and_contradictory_entries():
    assert mr.check_volume(EP, "50", 50) is None and mr.check_volume(EP, "50 %", 50) is None
    assert "contradicts" in mr.check_volume(EP, "100", 50)                   # the HW-04 mismatch
    assert "approved" in mr.check_volume(dict(EP, volume_pct=100.0), "100", 50)
    assert mr.check_volume(EP, "", 50) and mr.check_volume(EP, "half", 50) and mr.check_volume(None, "50", 50)


def test_unchanged_check():
    assert mr.check_unchanged(EP, dict(EP)) is None
    assert "muted" in mr.check_unchanged(EP, dict(EP, muted=True))
    assert mr.check_unchanged(EP, dict(EP, volume_pct=100.0)) and mr.check_unchanged(EP, dict(EP, id="other"))
    assert mr.check_unchanged(EP, None)


class _Ses:
    def __init__(self, answers):
        self.answers, self.asked = list(answers), []

    def cue(self, text, ask=False):
        self.asked.append(text)
        return self.answers.pop(0) if ask else ""


ARGS = types.SimpleNamespace(expect_device="Speakers (Realtek(R) Audio)", expect_volume=50.0, expect_distance_cm=40.0,
                             tone_amp=0.9)


def test_confirm_setup_accepts_after_a_rejected_entry():
    ses = _Ses(["laptop speakers", "100", "50", "40", "40 cm", "measured"])  # wrong volume, missing unit -> re-asked
    setup, reason = mr.confirm_setup(ses, ARGS, read=lambda: dict(EP))
    assert reason is None and setup["S1_output_device"] and setup["S2_volume"] and setup["S3_distance"]
    assert setup["distance_cm"] == 40.0
    assert [x["rejected"] is not None for x in setup["attempts"]] == [False, True, False, True, False, False]


def test_confirm_setup_stops_after_three_rejections_without_playback():
    ses = _Ses(["laptop speakers", "50", "40", "forty", "40"])
    setup, reason = mr.confirm_setup(ses, ARGS, read=lambda: dict(EP))
    assert reason == "distance not confirmed" and setup["S3_distance"] is False


def test_confirm_setup_rejects_wrong_device_and_volume_at_100():
    setup, reason = mr.confirm_setup(_Ses(["laptop speakers"] * 3), ARGS,
                                     read=lambda: dict(EP, name="Speakers (JBL Flip 5)"))
    assert reason == "output device not confirmed"
    setup, reason = mr.confirm_setup(_Ses(["laptop speakers", "100", "100", "100"]), ARGS,
                                     read=lambda: dict(EP, volume_pct=100.0))
    assert reason == "volume not confirmed"


# ---- recorded HW-04 data (evidence): MR1 reproduces the recorded FAIL; MR2 cannot turn it into a PASS ---------
@pytest.mark.skipif(not HW04_RAW.exists(), reason="HW-04 evidence not present")
def test_hw04_record_mr1_reproduces_fail_and_mr2_does_not_pass_it():
    raw = json.loads(HW04_RAW.read_text())
    r1 = mr.analyse(raw, (0, 0), (0, 0), criteria="MR1")
    assert not r1["pass"] and [k for k, v in r1["checks"].items() if not v] == ["M3_clap_level_6dB_above_quiet"]
    # HW-04 had no setup confirmation and a volume deviation (100 % vs 50 %): S checks are not met
    r2 = mr.analyse(raw, (0, 0), (0, 0), criteria="MR2", setup={"S2_volume": False})
    assert not r2["pass"]
    assert r2["checks"]["M11_win_audlvl_paired"] and r2["derived"]["clap_windows_in_ac_6dB"] >= 2
    assert r2["diagnostic"]["D1_clap_level_rise_nats"] == pytest.approx(0.23, abs=0.005)


# ---- HW-05 gap: an answer stating the distance was not measured can never be re-asked into a pass -------------
@pytest.mark.parametrize("text", ["idk prolly 40cm idk the exact measure i dont know how to measure", "about 40 cm",
                                  "~40 cm", "40 cm?", "maybe 40cm", "probably 40 cm", "roughly 40 cm", "not measured",
                                  "estimate 40 cm", "approx. 40 cm"])
def test_uncertain_distance_is_unverified(text):
    assert mr.distance_unverified(text) and mr.check_distance(text, 40.0)[0]


def test_hw05_distance_answers_now_stop_at_the_first_answer():
    ses = _Ses(["laptop speakers", "100", "idk prolly 40cm idk the exact measure i dont know how to measure", "40", "40cm"])
    setup, reason = mr.confirm_setup(ses, types.SimpleNamespace(**{**vars(ARGS), "expect_volume": 100.0}),
                                     read=lambda: dict(EP, volume_pct=100.0))
    assert reason == "distance stated as not measured / uncertain"
    assert setup["S3_distance"] is False and setup["distance_cm"] is None
    assert len([x for x in setup["attempts"] if x["item"] == "S3_distance"]) == 1       # never re-asked
    assert ses.answers == ["40", "40cm"]


def test_distance_needs_explicit_measured_confirmation():
    for word in ("yes", "", "i think so"):
        setup, reason = mr.confirm_setup(_Ses(["laptop speakers", "50", "40 cm", word]), ARGS, read=lambda: dict(EP))
        assert reason == "distance not confirmed as measured" and setup["S3_distance"] is False
