"""Microphone response to controlled sound (HW-03; HW-04 step E; HW-05 microphone retest). Technical audio check
only - it does NOT verify cry detection and does NOT settle the instructor's acceptance of the onboard microphone.

Phases (host clock; a window counts for a phase only if it lies wholly inside it, see collect()):
  quiet  20 s  nothing played, operator silent
  tone   15 s  1 kHz sine generated here (amplitude --tone-amp of full scale), played on the default output device
  quiet2 10 s
  clap   10 s  operator claps 3-5 times about 30 cm from the board (cued)

Board evidence per 1.024 s model window:
  #WIN    level = mean over the window's 64 frames of the frame log-energy of the classifier input (nats; frozen
          feature [64]); t = window time (ms since boot)
  #AUDLVL in_* = the exact int16 buffer given to the frozen feature extractor; l_* / r_* = raw I2S slots
          (l = onboard mic LINPUT1, r = headset RINPUT2); dc = mean, ac = RMS without the mean, min/max, clip; same t
  #HEALTH audio_overruns / audio_dma_err counters (capture errors)

Criteria (6 dB = factor 2 in RMS = 1.38 nats in energy; thresholds defined here, not in the PDF):
  MR1 (HW-04, as approved and executed; kept unchanged to reproduce the recorded HW-04 FAIL):
    M1 quiet >= 10 windows; M2 tone median #WIN level >= quiet + 1.38 nats; M3 clap MAX #WIN level >= quiet + 1.38
    nats; M4 >= 95 % valid; M5 no capture errors; M6 median in_ac(tone) >= 2 x quiet; M7 max in_ac(clap) >= 2 x quiet;
    M8 in_* == l_* in every window; M9 not stuck; M10 clipping <= 0.1 % (quiet/tone/quiet2), <= 1 % (claps).
  MR2 (HW-05; declared before the run, docs/hardware/hw05_mic_retest.md section 2):
    M3 REVISED: >= 2 clap-phase windows with classifier-input in_ac >= 2 x quiet median in_ac (transient response on
       linear RMS). Reason (offline, unchanged extractor, tests/host/test_m3_feature_level.c): a mean of 64 frame
       LOG energies barely moves for brief claps (single clap at +22.6 dB window RMS -> +0.30 nats), so MR1-M3 cannot
       test a transient. The MR1-M3 quantity is still reported as diagnostic D1 (not a pass condition).
    M11 every #WIN in a phase has an #AUDLVL with the same t and vice versa (window pairing / alignment).
    S1 output device = the approved one (Windows default playback endpoint name + speaker form factor) AND the
       operator types "laptop speakers";
    S2 volume: Windows master volume = approved % AND the operator's stated % equals it;
    S3 distance: the operator's measured distance WITH unit equals the approved distance (+-2 cm);
    S4 at tone start and after it: same device, same volume, not muted.
    S1-S3 are checked BEFORE any sound is played; a missing/contradictory entry is rejected (re-asked at most 3x),
    then the run stops INCOMPLETE without playback. S4 failing before the tone stops the run without playback.
    All of M1-M11 (M3 revised) and S1-S4 must PASS.
Informational: right-slot ratios (a tone on r with a flat l = slot-order problem), dB values, DC offsets,
max P(cry) per phase (NOT detection evidence).
Writes evidence/hardware/mic_<session>/ (levels.json, raw_windows.json, cues.jsonl, COMPLETE/INCOMPLETE).

Usage: python tools/hw/mic_response.py --session <S>m --log <session serial.log> [--criteria MR2]
       [--expect-device "Speakers (Realtek(R) Audio)" --expect-volume 50 --expect-distance-cm 40 --tone-amp 0.9]
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import statistics
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

WIN = re.compile(r"#WIN,t=(\d+),prob=([\d.]+),level=(-?[\d.]+),valid=(\d)")
AUD = re.compile(r"#AUDLVL,(.*)$")
HEALTH = re.compile(r"#HEALTH,.*?audio_overruns=(\d+),audio_dma_err=(\d+)")
SIX_DB_NATS = 2 * math.log(10 ** (6 / 20))      # power ratio of 6 dB in natural-log units = 1.38
SIX_DB_RMS = 10 ** (6 / 20)                     # 1.995: RMS ratio of 6 dB
PHASES = ("quiet", "tone", "quiet2", "clap")
WIN_S = 16384 / 16000                           # model window length (s)
EDGE_S = 0.1                                    # host log latency allowance (s)
MIN_CLAP_WINDOWS = 2                            # MR2-M3: 3-5 claps are requested -> at least 2 responding windows
DIST_TOL_CM = 2.0
SETUP_ATTEMPTS = 3
ENDPOINT_PS1 = pathlib.Path(__file__).resolve().parent / "audio_endpoint.ps1"


def parse_aud(line: str) -> dict | None:
    m = AUD.search(line)
    if not m:
        return None
    out = {}
    for kv in m.group(1).split(","):
        k, _, v = kv.partition("=")
        try:
            out[k] = float(v)
        except ValueError:
            return None
    need = {f"{s}_{f}" for s in ("in", "l", "r") for f in ("dc", "ac", "min", "max", "clip")} | {"n", "t"}
    return out if need <= out.keys() else None


def parse_win(line: str) -> dict | None:
    m = WIN.search(line)
    if not m:
        return None
    return {"t": int(m.group(1)), "prob": float(m.group(2)), "level": float(m.group(3)), "valid": m.group(4) == "1"}


def db(ratio: float | None) -> float | None:
    return None if not ratio or ratio <= 0 else round(20 * math.log10(ratio), 2)


def _med(xs):
    return statistics.median(xs) if xs else None


# ---- setup confirmation (S1-S3): pure functions, unit-tested -------------------------------------------------
_DIST = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(cm|mm|m|in|inch|inches)\s*$", re.I)
_TO_CM = {"cm": 1.0, "mm": 0.1, "m": 100.0, "in": 2.54, "inch": 2.54, "inches": 2.54}


def parse_distance_cm(text: str) -> float | None:
    """'40 cm' -> 40.0; a number without a unit, two numbers or anything else -> None (rejected, never guessed)."""
    m = _DIST.match(text or "")
    return None if not m else round(float(m.group(1)) * _TO_CM[m.group(2).lower()], 2)


def check_device(endpoint: dict | None, answer: str, expect_device: str) -> str | None:
    """None if OK, else the rejection reason."""
    if not endpoint:
        return "Windows playback device could not be read"
    if endpoint.get("name") != expect_device:
        return f"Windows default playback device is '{endpoint.get('name')}', approved: '{expect_device}'"
    if endpoint.get("form_factor") != 1:
        return f"default playback endpoint form factor {endpoint.get('form_factor')} is not 1 (speakers)"
    if (answer or "").strip().lower() != "laptop speakers":
        return "operator did not confirm 'laptop speakers'"
    return None


def check_volume(endpoint: dict | None, answer: str, expect_pct: float) -> str | None:
    if not endpoint or endpoint.get("volume_pct") is None:
        return "Windows volume could not be read"
    try:
        said = float((answer or "").strip().rstrip("%").strip())
    except ValueError:
        return f"volume entry '{answer}' is not a number"
    got = float(endpoint["volume_pct"])
    if abs(said - got) > 0.5:
        return f"stated volume {said:g} % contradicts Windows volume {got:g} %"
    if abs(got - expect_pct) > 0.5:
        return f"Windows volume {got:g} % differs from the approved {expect_pct:g} %"
    return None


_UNSURE = re.compile(r"\b(idk|dunno|maybe|prolly|probably|about|approx\w*|around|roughly|guess\w*|estimat\w*|not sure|"
                     r"don'?t know|do not know|unknown|unmeasured|not measured)\b|[~?]", re.I)


def distance_unverified(answer: str) -> bool:
    """HW-05 gap: 'idk prolly 40cm ...' then '40cm' passed. Any answer that states uncertainty makes S3 unverifiable
    for the whole run (it is never re-asked into a pass)."""
    return bool(_UNSURE.search(answer or ""))


def check_distance(answer: str, expect_cm: float) -> tuple[str | None, float | None]:
    if distance_unverified(answer):
        return f"distance entry '{answer}' states it was not measured / is uncertain", None
    cm = parse_distance_cm(answer)
    if cm is None:
        return f"distance entry '{answer}' needs one number and a unit (cm, mm, m, in)", None
    if abs(cm - expect_cm) > DIST_TOL_CM:
        return f"distance {cm:g} cm differs from the approved {expect_cm:g} cm (+-{DIST_TOL_CM:g})", cm
    return None, cm


def check_unchanged(ref: dict | None, now: dict | None) -> str | None:
    """S4: the playback endpoint at tone start / after the tone equals the confirmed one and is not muted."""
    if not ref or not now:
        return "Windows playback device could not be read"
    for k in ("id", "name", "volume_pct"):
        if ref.get(k) != now.get(k):
            return f"playback {k} changed: {ref.get(k)} -> {now.get(k)}"
    if now.get("muted"):
        return "laptop output is muted"
    return None


# ---- analysis ------------------------------------------------------------------------------------------------
def _pairing(w: list[dict], a: list[dict]) -> tuple[int, int]:
    tw = {x["t"] for x in w if x["valid"]}
    ta = {int(x["t"]) for x in a}
    return len(tw - ta), len(ta - tw)


def analyse(phases: dict[str, dict], health_before: tuple[int, int] | None,
            health_after: tuple[int, int] | None, criteria: str = "MR2", setup: dict | None = None) -> dict:
    """phases[name] = {"win": [parse_win dicts], "aud": [parse_aud dicts]} (valid windows only carry #AUDLVL).
    setup = {"S1_output_device": bool, ...} from the run (MR2 only)."""
    if criteria not in ("MR1", "MR2"):
        raise ValueError(criteria)
    summ = {}
    for k in PHASES:
        w = phases.get(k, {}).get("win", [])
        a = phases.get(k, {}).get("aud", [])
        lv = [x["level"] for x in w if x["valid"]]
        n_samples = sum(x["n"] for x in a)
        w_only, a_only = _pairing(w, a)
        summ[k] = {
            "windows": len(w), "valid": sum(1 for x in w if x["valid"]), "aud_windows": len(a),
            "unpaired_win": w_only, "unpaired_aud": a_only,
            "level_median": _med(lv), "level_max": max(lv) if lv else None,
            "max_prob_not_detection_evidence": max((x["prob"] for x in w), default=None),
            "in_ac_median": _med([x["in_ac"] for x in a]), "in_ac_max": max((x["in_ac"] for x in a), default=None),
            "l_ac_median": _med([x["l_ac"] for x in a]), "r_ac_median": _med([x["r_ac"] for x in a]),
            "r_ac_max": max((x["r_ac"] for x in a), default=None),
            "in_dc_median": _med([x["in_dc"] for x in a]), "r_dc_median": _med([x["r_dc"] for x in a]),
            "in_clip_samples": int(sum(x["in_clip"] for x in a)), "samples": int(n_samples),
            "in_clip_fraction": (sum(x["in_clip"] for x in a) / n_samples) if n_samples else None,
            "stuck_windows": sum(1 for x in a if x["in_max"] <= x["in_min"]),
            "in_neq_l_windows": sum(1 for x in a if any(x[f"in_{f}"] != x[f"l_{f}"] for f in ("dc", "ac", "min", "max", "clip"))),
        }
    q, t, c = summ["quiet"], summ["tone"], summ["clap"]
    qa = q["in_ac_median"]
    ratio = lambda num, den: (num / den) if (num is not None and den) else None   # noqa: E731
    r_q = summ["quiet"]["r_ac_median"]
    derived = {
        "tone_over_quiet_in_ac": ratio(t["in_ac_median"], qa), "clap_max_over_quiet_in_ac": ratio(c["in_ac_max"], qa),
        "tone_over_quiet_r_ac": ratio(t["r_ac_median"], r_q), "clap_max_over_quiet_r_ac": ratio(c["r_ac_max"], r_q),
    }
    derived.update({k + "_db": db(v) for k, v in list(derived.items())})
    ql = q["level_median"]
    derived["tone_minus_quiet_level_nats"] = (t["level_median"] - ql) if (
        t["level_median"] is not None and ql is not None) else None
    derived["clap_max_minus_quiet_level_nats"] = (c["level_max"] - ql) if (
        c["level_max"] is not None and ql is not None) else None
    clap_a = phases.get("clap", {}).get("aud", [])
    derived["clap_windows_in_ac_6dB"] = sum(1 for x in clap_a if qa and x["in_ac"] >= SIX_DB_RMS * qa)
    overruns = errs = None
    if health_before and health_after:
        overruns = health_after[0] - health_before[0]
        errs = health_after[1] - health_before[1]
    derived["audio_overruns_delta"], derived["audio_dma_err_delta"] = overruns, errs
    m3_level = ql is not None and c["level_max"] is not None and c["level_max"] >= ql + SIX_DB_NATS
    chk = {
        "M1_quiet_measured": q["aud_windows"] >= 10 and ql is not None,
        "M2_tone_level_6dB_above_quiet": ql is not None and t["level_median"] is not None and t["level_median"] >= ql + SIX_DB_NATS,
    }
    if criteria == "MR1":
        chk["M3_clap_level_6dB_above_quiet"] = m3_level
    else:
        chk["M3r_clap_input_ac_6dB_in_2_windows"] = derived["clap_windows_in_ac_6dB"] >= MIN_CLAP_WINDOWS
    chk.update({
        "M4_valid_windows_95pct": all(summ[k]["windows"] and summ[k]["valid"] / summ[k]["windows"] >= 0.95 for k in PHASES),
        "M5_no_capture_errors": overruns == 0 and errs == 0,
        "M6_input_tone_6dB_above_quiet": (derived["tone_over_quiet_in_ac"] or 0) >= SIX_DB_RMS,
        "M7_input_clap_6dB_above_quiet": (derived["clap_max_over_quiet_in_ac"] or 0) >= SIX_DB_RMS,
        "M8_input_equals_left_slot": all(summ[k]["aud_windows"] > 0 and summ[k]["in_neq_l_windows"] == 0 for k in PHASES),
        "M9_not_stuck": all(summ[k]["stuck_windows"] == 0 for k in PHASES),
        "M10_not_saturated": all(summ[k]["in_clip_fraction"] is not None and summ[k]["in_clip_fraction"] <= 0.001
                                 for k in ("quiet", "tone", "quiet2"))
        and summ["clap"]["in_clip_fraction"] is not None and summ["clap"]["in_clip_fraction"] <= 0.01,
    })
    diagnostic = {}
    if criteria == "MR2":
        chk["M11_win_audlvl_paired"] = all(summ[k]["unpaired_win"] == 0 and summ[k]["unpaired_aud"] == 0
                                           and summ[k]["aud_windows"] > 0 for k in PHASES)
        s = setup or {}
        for name in ("S1_output_device", "S2_volume", "S3_distance", "S4_unchanged_unmuted_at_tone"):
            chk[name] = s.get(name) is True
        diagnostic["D1_clap_level_rise_nats"] = derived["clap_max_minus_quiet_level_nats"]
        diagnostic["D1_mr1_m3_rule_met"] = m3_level
        diagnostic["D1_note"] = ("mean of frame log-energies (feature [64]); brief transients barely move it - "
                                 "diagnostic only, not a pass condition (MR2)")
    diag = []
    if not chk["M6_input_tone_6dB_above_quiet"] and (derived["tone_over_quiet_r_ac"] or 0) >= SIX_DB_RMS:
        diag.append("tone appears on the RIGHT slot (headset input) but not on the left: slot order / routing problem")
    if not chk["M6_input_tone_6dB_above_quiet"] and (derived["tone_over_quiet_r_ac"] or 0) < SIX_DB_RMS:
        diag.append("neither slot responds to the tone: analogue path (capsule, bias, PGA, input select) or no sound reached the board")
    if not chk["M9_not_stuck"]:
        diag.append("constant samples in at least one window: capture stuck")
    if not chk["M10_not_saturated"]:
        diag.append("clipping above the limit: gain too high or sound too loud")
    if criteria == "MR2" and not chk["M11_win_audlvl_paired"]:
        diag.append("#WIN and #AUDLVL windows do not pair by t: truncated/lost lines or misaligned statistics")
    return {"criteria": criteria, "phases": summ, "derived": derived, "checks": chk, "diagnostic": diagnostic,
            "diagnosis": diag, "pass": all(chk.values()), "six_db_nats": SIX_DB_NATS, "six_db_rms": SIX_DB_RMS}


# ---- log windows -----------------------------------------------------------------------------------------------
def in_phase(tt: float, t0: float, t1: float) -> bool:
    """A window logged at host time tt covers about [tt - 1.024 s, tt]: count it only if it lies wholly in [t0, t1]
    (EDGE_S allows for the print/USB latency). Windows straddling a phase change are excluded."""
    return t0 + WIN_S + EDGE_S <= tt <= t1 + EDGE_S


def collect(log, t0: float, t1: float) -> dict:
    win, aud = [], []
    for tt, l in log.since_t(t0, "#WIN"):
        d = parse_win(l)
        if d and in_phase(tt, t0, t1):
            win.append({**d, "host_t": round(tt, 3)})
    for tt, l in log.since_t(t0, "#AUDLVL"):
        d = parse_aud(l)
        if d and in_phase(tt, t0, t1):
            aud.append({**d, "host_t": round(tt, 3)})
    return {"win": win, "aud": aud, "t0": round(t0, 3), "t1": round(t1, 3)}


def health_at(log, t: float, before: bool, wait_s: float = 25.0) -> tuple[int, int] | None:
    """Last #HEALTH counters at or before t, or the first one after t (waits up to wait_s for it)."""
    end = time.time() + wait_s
    while True:
        log.poll()
        hs = [(tt, HEALTH.search(l)) for tt, l in log.since_t(0, "#HEALTH")]
        hs = [(tt, (int(m.group(1)), int(m.group(2)))) for tt, m in hs if m]
        pick = [v for tt, v in hs if tt <= t] if before else [v for tt, v in hs if tt > t]
        if pick:
            return pick[-1] if before else pick[0]
        if before or time.time() > end:
            return None
        time.sleep(0.5)


def tone_wav(seconds=15.0, f=1000.0, amp=0.9) -> str:
    import wave
    n = int(16000 * seconds)
    frames = bytearray()
    for i in range(n):
        v = int(amp * 32767 * math.sin(2 * math.pi * f * i / 16000))
        frames += v.to_bytes(2, "little", signed=True)
    path = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(bytes(frames))
    return path


def read_endpoint() -> dict | None:
    """Default playback device, volume and mute state via tools/hw/audio_endpoint.ps1 (read-only)."""
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ENDPOINT_PS1)],
                           capture_output=True, text=True, timeout=30)
        return json.loads(p.stdout.strip().splitlines()[-1]) if p.returncode == 0 and p.stdout.strip() else None
    except Exception:  # noqa: BLE001 - unreadable -> setup check fails (never assumed)
        return None


def _abort(ses, reason: str, setup: dict, extra: dict | None = None) -> int:
    print(f"\nSTOP before playback: {reason}\nNo sound was played. Mute the laptop speaker.")
    (ses.dir / "setup.json").write_text(json.dumps(setup, indent=2) + "\n")
    ses.finish(required=0, ok=False, extra={"aborted": reason, "setup": setup, **(extra or {})})
    return 2


def confirm_setup(ses, a, read=read_endpoint) -> tuple[dict, str | None]:
    """S1-S3 with separate questions; each answer is re-asked at most SETUP_ATTEMPTS times. Returns (setup, reason)."""
    setup: dict = {"expect": {"device": a.expect_device, "volume_pct": a.expect_volume,
                              "distance_cm": a.expect_distance_cm, "tone_amp_fs": a.tone_amp},
                   "attempts": []}

    def ask(key, question, check, final=lambda: False):
        for i in range(SETUP_ATTEMPTS):
            ep = read()
            ans = ses.cue(question(ep or {}), ask=True)
            reason = check(ep, ans)
            setup["attempts"].append({"item": key, "answer": ans, "endpoint": ep, "rejected": reason})
            if reason is None:
                setup[key] = True
                return ep, ans
            if final():
                print(f"    REJECTED: {reason} - this item cannot be confirmed in this run")
                break
            print(f"    REJECTED: {reason}" + ("" if i + 1 < SETUP_ATTEMPTS else " (last attempt)"))
        setup[key] = False
        return None, None

    ask("S1_output_device",
        lambda ep: (f"OUTPUT DEVICE: Windows will play the tone on '{ep.get('name', '(unreadable)')}'. Is that the "
                    "laptop's own built-in speaker, with no Bluetooth speaker or headphones connected? "
                    "Type: laptop speakers"),
        lambda ep, ans: check_device(ep, ans, a.expect_device))
    if not setup["S1_output_device"]:
        return setup, "output device not confirmed"
    ask("S2_volume", lambda ep: f"VOLUME: type the Windows volume you set, number only (approved: {a.expect_volume:g})",
        lambda ep, ans: check_volume(ep, ans, a.expect_volume))
    if not setup["S2_volume"]:
        return setup, "volume not confirmed"
    dist = {}

    def dcheck(ep, ans):
        if distance_unverified(ans):
            dist["unverified"] = True
        r, cm = check_distance(ans, a.expect_distance_cm)
        dist["cm"] = cm
        return r
    ask("S3_distance", lambda ep: ("DISTANCE: measure from the laptop speaker to the RT-Spark board and type it WITH "
                                   "its unit (e.g. '40 cm')"), dcheck, final=lambda: dist.get("unverified", False))
    setup["distance_cm"] = dist.get("cm")
    if dist.get("unverified"):
        setup["S3_distance"] = False
        setup["distance_cm"] = None
        return setup, "distance stated as not measured / uncertain"
    if not setup["S3_distance"]:
        return setup, "distance not confirmed"
    ask("S3_distance", lambda ep: "MEASURED: did you measure that distance with a ruler or tape just now? Type: measured",
        lambda ep, ans: None if (ans or "").strip().lower() == "measured" else "operator did not confirm 'measured'",
        final=lambda: True)
    if not setup["S3_distance"]:
        setup["distance_cm"] = None
        return setup, "distance not confirmed as measured"
    ref = read()
    setup["confirmed_endpoint"] = ref
    r = check_device(ref, "laptop speakers", a.expect_device) or check_volume(ref, str(ref.get("volume_pct")) if ref else "",
                                                                             a.expect_volume)
    if r:
        setup["S1_output_device"] = setup["S2_volume"] = False
        return setup, f"playback device changed after confirmation: {r}"
    return setup, None


def main() -> int:
    import winsound
    from session_common import LogTail, Session, require_identity

    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--criteria", choices=["MR1", "MR2"], default="MR2")
    ap.add_argument("--expect-device", default="Speakers (Realtek(R) Audio)")
    ap.add_argument("--expect-volume", type=float, default=50.0)
    ap.add_argument("--expect-distance-cm", type=float, default=40.0)
    ap.add_argument("--tone-amp", type=float, default=0.9)
    ap.add_argument("--expect-build", default=None, help="exact #ID build stamp, e.g. 'Nov 19 2026 19:52:46'")
    a = ap.parse_args()
    if not 0.05 <= a.tone_amp <= 0.95:
        raise SystemExit("--tone-amp must be within 0.05..0.95 of full scale")
    log = LogTail(pathlib.Path(a.log))
    want = {"fw": "bm-main", "model": "cry-a021629081", "thr": 0.94, "buz": "muted"}
    if a.expect_build:
        want["build"] = a.expect_build
    ident = require_identity(log, time.time() - 30, want)
    ses = Session(a.session, "mic")
    if a.criteria == "MR1":
        setup = {"criteria": "MR1", "volume_distance": ses.cue("Laptop output volume (%) and speaker distance (state the unit)?", ask=True)}
    else:
        setup, reason = confirm_setup(ses, a)
        if reason:
            return _abort(ses, reason, setup, {"identity": ident})
        ses.cue(f"Setup confirmed: {setup['confirmed_endpoint']['name']}, {setup['confirmed_endpoint']['volume_pct']:g} %, "
                f"{setup['distance_cm']:g} cm. The laptop output must be UNMUTED now (the tone plays after 20 s of quiet).")
        ep = read_endpoint()
        if ep and ep.get("muted"):
            ses.cue("The laptop output is MUTED: unmute it (do not change the volume), then press Enter.", ask=True)
            ep = read_endpoint()
        r = check_unchanged(setup["confirmed_endpoint"], ep)
        if r:
            setup["S4_unchanged_unmuted_at_tone"] = False
            return _abort(ses, f"S4: {r}", setup, {"identity": ident})
    phases = {}
    ses.cue("QUIET for 20 s: nobody speaks, nothing plays. Press Enter to start.", ask=True)
    t_start = time.time()
    hb = health_at(log, t_start, before=True)
    t = time.time(); time.sleep(20); phases["quiet"] = collect(log, t, time.time())
    path = tone_wav(amp=a.tone_amp)
    if a.criteria == "MR2":
        ep0 = read_endpoint()
        r = check_unchanged(setup["confirmed_endpoint"], ep0)
        setup["endpoint_at_tone"] = ep0
        if r:
            setup["S4_unchanged_unmuted_at_tone"] = False
            pathlib.Path(path).unlink(missing_ok=True)
            (ses.dir / "raw_windows.json").write_text(json.dumps(phases, indent=1) + "\n")
            return _abort(ses, f"S4 at tone start: {r}", setup, {"identity": ident})
    t = time.time(); winsound.PlaySound(path, winsound.SND_FILENAME); phases["tone"] = collect(log, t, time.time())
    pathlib.Path(path).unlink(missing_ok=True)
    if a.criteria == "MR2":
        ep1 = read_endpoint()
        setup["endpoint_after_tone"] = ep1
        setup["S4_unchanged_unmuted_at_tone"] = check_unchanged(setup["confirmed_endpoint"], ep1) is None
    t = time.time(); time.sleep(10); phases["quiet2"] = collect(log, t, time.time())
    ses.cue("CLAP: press Enter, wait about 1 s, then clap 3-5 times about 30 cm from the board, spread over ~8 s.", ask=True)
    t = time.time(); time.sleep(10); phases["clap"] = collect(log, t, time.time())
    t_end = time.time()
    ha = health_at(log, t_end, before=False)
    res = analyse(phases, hb, ha, criteria=a.criteria, setup=setup)
    rec = {"identity": ident, "setup": setup, "tone_amp_fs": a.tone_amp, "health_before": hb, "health_after": ha, **res}
    (ses.dir / "levels.json").write_text(json.dumps(rec, indent=2) + "\n")
    (ses.dir / "raw_windows.json").write_text(json.dumps(phases, indent=1) + "\n")
    for k, v in res["checks"].items():
        print(f"{k}: {'PASS' if v else 'FAIL'}")
    print(json.dumps(res["derived"], indent=1))
    if res["diagnostic"]:
        print("diagnostic:", json.dumps(res["diagnostic"]))
    for d in res["diagnosis"]:
        print("DIAGNOSIS:", d)
    print("NOTE: a PASS shows capture and response only; it does NOT verify cry detection.")
    print(">>> MUTE THE LAPTOP SPEAKER NOW.")
    return 0 if ses.finish(required=0, extra={"criteria": a.criteria, "checks": res["checks"], "diagnosis": res["diagnosis"]},
                           ok=res["pass"]) else 1


if __name__ == "__main__":
    sys.exit(main())
