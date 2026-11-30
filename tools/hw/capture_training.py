"""Device-domain TRAINING feature capture (approved hardware session only; never uploads/resets).

Preconditions: the board runs env:featdump (prints #FEAT windows; features only, no audio);
the laptop speaker plays manifest clips at a fixed, recorded volume and distance.

Flow (one call = one session):
  1. verify the playback manifest (files, SHA-256, licence, split == train)
  2. confirm the firmware identity from the console (#BOOT fw=bm-main + #AUDIO codec_cfg=1)
  3. operator cues: placement, speaker distance, volume (recorded)
  4. for each clip: play it (blocking), collect #FEAT windows emitted during playback;
     accept the clip only if >= 1 complete window, no invalid #WIN and no new audio overrun
  5. N live silence episodes (nothing played) labelled non-cry/silence
  6. save ml/data/device/<session>/features.npz (+ per-window metadata), re-open and check it
  7. COMPLETE.json / INCOMPLETE.json with accepted/rejected counts and reasons
Then (optional --train): merge -> train -> export -> C parity -> pio build (all offline).

The board console is read from the session's continuous capture file (serial_capture.py), and the
running image must identify itself positively through its periodic #ID line with dump=1.

Usage: python tools/hw/capture_training.py --session S1 --log <session serial.log> --manifest ml/manifest/playback_train.csv [--train]
"""
from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import wave
import winsound

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "ml"))
from session_common import ROOT, LogTail, Session, read_manifest, require_identity  # noqa: E402

FEAT = re.compile(r"#FEAT,(\d+),(\d),((?:-?[\d.]+,?){12})")
SILENCE_EPISODES = 10
SILENCE_S = 6.0


# ---- window/playback alignment (HW-08 audit; ml/diag/capture_alignment.py for sessions recorded before this) --------
START_LAT_MAX, END_LAT_MAX, EPS_MAX, SPAN = 0.15, 0.25, 0.08, 1.040
FEAT5 = re.compile(r"#FEAT,(\d+),5,")


def contained_window(tau: float, t_start: float, t_end: float) -> bool:
    """Window logged at host time tau covers [tau - eps - 1.040, tau - eps], eps in [0, EPS_MAX]. Sound is playing during
    [t_start + START_LAT_MAX, t_end - END_LAT_MAX] at least (t_start/t_end bracket the blocking PlaySound call).
    True only if the window lies inside that interval for every admissible latency."""
    return tau - EPS_MAX - SPAN >= t_start + START_LAT_MAX and tau <= t_end - END_LAT_MAX


def window_times(lines_t: list[tuple[float, str]]) -> dict[int, float]:
    return {int(m.group(1)): t for t, l in lines_t if (m := FEAT5.search(l))}


def prepare(path: pathlib.Path) -> tuple[str, float]:
    """Load/resample/write the temp WAV BEFORE timing starts (so t_start brackets only the OS playback call)."""
    import audio_io  # ml/audio_io.py (soundfile + scipy)
    x = audio_io.load(str(path), max_seconds=30)
    pcm = audio_io.to_pcm(x)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        tmp = f.name
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm.tobytes())
    return tmp, len(pcm) / 16000


def play_timed(tmp: str) -> tuple[float, float]:
    t_start = time.time()
    winsound.PlaySound(tmp, winsound.SND_FILENAME)
    t_end = time.time()
    pathlib.Path(tmp).unlink(missing_ok=True)
    return t_start, t_end


def play(path: pathlib.Path) -> float:
    """Play through the default output with the OS player (16-bit WAV). Returns duration."""
    import audio_io  # ml/audio_io.py (soundfile + scipy)
    x = audio_io.load(str(path), max_seconds=30)
    pcm = audio_io.to_pcm(x)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        tmp = f.name
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm.tobytes())
    winsound.PlaySound(tmp, winsound.SND_FILENAME)
    pathlib.Path(tmp).unlink(missing_ok=True)
    return len(pcm) / 16000


def windows(lines: list[str]) -> dict[int, list[float]]:
    parts: dict[int, dict[int, list[float]]] = {}
    for l in lines:
        m = FEAT.search(l)
        if m:
            parts.setdefault(int(m.group(1)), {})[int(m.group(2))] = [float(v) for v in m.group(3).strip(",").split(",")]
    return {w: sum((p[i] for i in range(6)), []) for w, p in parts.items() if len(p) == 6}


def overruns(lines: list[str]) -> int | None:
    vals = [int(m.group(1)) for l in lines for m in [re.search(r"audio_overruns=(\d+)", l)] if m]
    return vals[-1] if vals else None


# ---- operator condition flags (HW-09; entered right after each trial, before any model has scored it) --------------
CONDITION_RULE = ("n = nothing notable beyond the usual room sound; "
                  "a = a non-playback sound was audible (e.g. chopping, chickens) but the cry was still clearly heard; "
                  "o = CLEARLY OBSCURED: a non-playback sound was about as loud as or louder than the playback for "
                  "roughly half of the clip or more, so you could not follow the cry")
CRY_CODES = {"n": "none", "a": "audible", "o": "obscured"}


def condition_record(kind: str, code: str, note: str) -> dict:
    """kind 'cry' -> code n/a/o (a and o need a note); kind 'ambient' -> the note (what was audible) is required.
    Flags are metadata only: a flagged trial is never dropped, relabelled or replaced."""
    note = note.strip()
    if kind == "ambient":
        if not note:
            raise ValueError("describe what was audible (e.g. 'chickens outside, no chopping')")
        return {"condition": "ambient", "condition_note": note}
    if code not in CRY_CODES:
        raise ValueError("answer n, a or o")
    if code != "n" and not note:
        raise ValueError("a short note is required for a or o (e.g. 'chopping next room')")
    return {"condition": CRY_CODES[code], "condition_note": note}


def ask_condition(ses, kind: str, label: str) -> dict:
    """Code first (cue() repeats until n/a/o), then the note, repeated until it is valid."""
    code = "" if kind == "ambient" else ses.cue(f"CONDITIONS during {label}: {CONDITION_RULE}", ask=True,
                                                choices=("n", "a", "o"))
    if code == "n":
        return condition_record(kind, code, "")
    prompt = (f"CONDITIONS during ambient trial {label}: what could you hear? (required text)" if kind == "ambient"
              else "note (what, roughly how loud/long):")
    while True:
        try:
            return condition_record(kind, code, ses.cue(prompt, ask=True))
        except ValueError as e:
            print("   ", e)


def parse_obscured(ans: str, n: int) -> list[int]:
    """End-of-block flag: 'none' or clip numbers 1..n separated by spaces/commas."""
    a = ans.strip().lower()
    if a == "none":
        return []
    nums = sorted({int(x) for x in a.replace(",", " ").split()}) if a else None
    if not nums or any(k < 1 or k > n for k in nums):
        raise ValueError(f"type 'none' or clip numbers between 1 and {n}")
    return nums


def reused_setup(prev_dir: pathlib.Path, expect_cm: float, endpoint_now: dict | None, check_unchanged) -> tuple[dict, str | None]:
    """Same distance as an earlier block of this session: reuse its confirmed setup; the Windows endpoint is re-read
    automatically (same device id/name/volume, unmuted). The distance must be the one confirmed in that block."""
    import json
    prev = json.loads((prev_dir / "setup.json").read_text())
    if not prev.get("S3_distance") or prev.get("distance_cm") != expect_cm:
        return prev, f"previous block {prev_dir.name} did not confirm {expect_cm} cm"
    changed = check_unchanged(prev.get("confirmed_endpoint"), endpoint_now)
    setup = {**{k: v for k, v in prev.items() if k != "attempts"}, "reused_from": prev_dir.name,
             "endpoint_now": endpoint_now, "S4_unchanged_unmuted_at_start": changed is None}
    return setup, (f"S4: {changed}" if changed else None)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--train", action="store_true", help="REFUSED: would overwrite the frozen baseline model header")
    ap.add_argument("--splits", default="train", help="comma list of allowed manifest splits (train, val); never test")
    ap.add_argument("--expect-device", default="Speakers (Realtek(R) Audio)")
    ap.add_argument("--expect-volume", type=float, required=True)
    ap.add_argument("--expect-distance-cm", type=float, required=True)
    ap.add_argument("--expect-build", default=None)
    ap.add_argument("--feature-version", default="BMFEAT1", help="extractor of the running image (BMFEAT2 = C3)")
    ap.add_argument("--silence-episodes", "--noplay-trials", dest="silence_episodes", type=int, default=SILENCE_EPISODES,
                    help="live silence trials after the clips (default 10; HW-09 uses 0 or 2 to respect its 40-trial cap)")
    ap.add_argument("--noplay-category", choices=("silence", "ambient"), default="silence",
                    help="label of the no-playback trials: 'silence' (HW-08) or 'ambient' non-cry room trials (HW-09)")
    ap.add_argument("--flag-conditions", action="store_true",
                    help="HW-09: record room conditions per block and per trial (operator flags, before any scoring)")
    ap.add_argument("--flag-mode", choices=("per-trial", "end", "room"), default="per-trial",
                    help="per-trial prompts; 'end' = end-of-block obscured clip numbers + what was audible; "
                         "'room' = only what was audible (no obscured flags; HW-09 amendment 3)")
    ap.add_argument("--reuse-setup", default=None,
                    help="capture dir of an earlier block at the SAME distance: skip the typed setup prompts")
    a = ap.parse_args()
    if not 0 <= a.silence_episodes <= SILENCE_EPISODES:
        raise SystemExit(f"--silence-episodes must be 0..{SILENCE_EPISODES}")
    if a.train:
        raise SystemExit("refusing --train: ml/train.py would overwrite src/audio/cry_model_data.h (frozen baseline); "
                         "retrain with the ml/c2 pipeline instead")
    allowed = set(a.splits.split(","))
    if not allowed <= {"train", "val"}:
        raise SystemExit("capture is for train/val clips only - never the test split")
    rows = read_manifest(ROOT / a.manifest, allowed)
    log = LogTail(pathlib.Path(a.log))
    want = {"fw": "bm-main", "dump": 1, "buz": "muted"}
    if a.expect_build:
        want["build"] = a.expect_build
    ident = require_identity(log, time.time() - 30, want)
    ses = Session(a.session, "capture")
    (ses.dir / "identity.json").write_text(__import__("json").dumps(ident, indent=2) + chr(10))
    import evaluate_acoustic as ea
    import mic_response as mr
    if a.reuse_setup:
        setup, reason = reused_setup(ROOT / "evidence" / "hardware" / a.reuse_setup, a.expect_distance_cm,
                                     mr.read_endpoint(), mr.check_unchanged)
    else:
        setup, reason = ea.setup_checks(ses, a, mr.read_endpoint)  # device, volume, MEASURED distance, unmuted
    (ses.dir / "setup.json").write_text(__import__("json").dumps(setup, indent=2) + chr(10))
    if reason:
        ses.finish(required=0, ok=False, extra={"aborted": reason})
        print(f"STOP before playback: {reason}. No clip was played.")
        return 2
    stopped = None
    try:
        t0 = time.time()
        block_cond = ""
        per_trial = a.flag_conditions and a.flag_mode == "per-trial"
        if per_trial:
            while not block_cond:
                block_cond = ses.cue("ROOM CONDITIONS before this block (what is audible now, e.g. 'chopping in kitchen, "
                                     "chickens outside'; required text)", ask=True)
        ses.cue(f"PLAYBACK ABOUT TO BEGIN: the laptop speaker will play {len(rows)} clip(s) at the set volume"
                + (f", then {a.silence_episodes} no-playback trial(s) of {SILENCE_S:.0f} s" if a.silence_episodes else "")
                + ". No talking during playback. Press Enter to start.", ask=True)
        X, y, meta, CONT, TAU, COND = [], [], [], [], [], []
        for i, r in enumerate(rows):
            changed = mr.check_unchanged(setup["confirmed_endpoint"], mr.read_endpoint())
            if changed:
                stopped = f"S4 before clip {i + 1}: {changed}"
                print("STOP:", stopped, "- remaining clips not played; captured windows are kept")
                break
            tmp, dur = prepare(ROOT / "ml" / "data" / "raw" / r["path"])
            ov0 = overruns(log.since(t0, "#HEALTH"))
            t_start, t_end = play_timed(tmp)
            time.sleep(1.2)                                  # let the last window complete
            win = windows(log.since(t_start + 0.3, "#FEAT"))
            taus = window_times(log.since_t(t_start - 1.0, "#FEAT"))
            bad = [l for l in log.since(t_start, "#WIN") if "valid=0" in l]
            ov1 = overruns(log.since(t0, "#HEALTH"))
            cont = {w: (w in taus and contained_window(taus[w], t_start, t_end)) for w in win}
            item = {"clip_id": r["clip_id"], "label": r["label"], "category": r["category"], "group": r["group"],
                    "seconds": round(dur, 2), "windows": len(win), "contained": int(sum(cont.values())),
                    "t_start": round(t_start, 3), "t_end": round(t_end, 3)}
            cond = ask_condition(ses, "cry", f"clip {i + 1}/{len(rows)}") if per_trial else \
                {"condition": "unflagged", "condition_note": ""}
            item.update(cond)
            if not win:
                ses.reject(item, "no complete #FEAT window")
            elif bad:
                ses.reject(item, f"{len(bad)} invalid audio windows")
            elif ov0 is not None and ov1 is not None and ov1 > ov0:
                ses.reject(item, "audio overrun during playback")
            else:
                ses.accept(item)
                ck_X, ck_y, ck_w, ck_c, ck_t = [], [], [], [], []
                for w, v in sorted(win.items()):
                    # cry label only for windows provably inside the playback; other cry-clip windows excluded (-1);
                    # non-cry clip windows stay non-cry (any extra portion is room noise)
                    lab = (1 if cont[w] else -1) if r["label"] == "cry" else 0
                    X.append(v); y.append(lab); CONT.append(cont[w]); TAU.append(taus.get(w, float("nan")) - t_start)
                    meta.append((r["clip_id"], r["group"], r["category"], w)); COND.append(cond["condition"])
                    ck_X.append(v); ck_y.append(lab); ck_w.append(w); ck_c.append(cont[w]); ck_t.append(taus.get(w, float("nan")) - t_start)
                ckdir = ROOT / "ml" / "data" / "device" / a.session / "clips"
                ckdir.mkdir(parents=True, exist_ok=True)          # checkpoint: completed clips survive an interruption
                np.savez_compressed(ckdir / f"{i:03d}.npz", X=np.array(ck_X, np.float32), y=np.array(ck_y, np.int8),
                                    window=np.array(ck_w), contained=np.array(ck_c), tau_rel=np.array(ck_t),
                                    clip=np.array(r["clip_id"]), t_start=np.array(t_start), t_end=np.array(t_end))
            print(f"[{i + 1}/{len(rows)}] {r['clip_id']}: {item['windows']} windows, {item['contained']} contained")
        nk = "silence" if a.noplay_category == "silence" else "ambient"
        ncat = "silence" if nk == "silence" else "ambient_room"
        for k in range(a.silence_episodes):
            print(f"\n>>> NO-PLAYBACK trial {k + 1}/{a.silence_episodes}: nothing plays for {SILENCE_S:.0f} s "
                  f"(label: {'silence' if nk == 'silence' else 'ambient non-cry'})")
            before = time.time()
            time.sleep(SILENCE_S)
            win = windows(log.since(before + 0.3, "#FEAT"))
            item = {"clip_id": f"{nk}:{a.session}:{k}", "label": "noncry", "category": ncat,
                    "group": f"{nk}:{a.session}", "seconds": SILENCE_S, "windows": len(win)}
            cond = ask_condition(ses, "ambient", f"{k + 1}/{a.silence_episodes}") if per_trial else \
                {"condition": "unflagged", "condition_note": ""}
            item.update(cond)
            if win:
                ses.accept(item)
                for w, v in sorted(win.items()):
                    X.append(v); y.append(0); meta.append((item["clip_id"], item["group"], ncat, w))
                    CONT.append(True); TAU.append(float("nan")); COND.append(cond["condition"])
            else:
                ses.reject(item, "no window during silence")
        if a.flag_conditions and a.flag_mode in ("end", "room"):   # questions after the block, before any scoring
            played = [it for it in ses.accepted + ses.rejected if not it["clip_id"].startswith(("ambient:", "silence:"))]
            order = {r["clip_id"]: n + 1 for n, r in enumerate(rows)}
            while a.flag_mode == "end":
                try:
                    obs = parse_obscured(ses.cue(f"END OF BLOCK: were any clips CLEARLY OBSCURED (another sound about as "
                                                 f"loud as the playback for about half the clip)? Type clip numbers "
                                                 f"1-{len(rows)} or 'none'", ask=True), len(rows))
                    break
                except ValueError as e:
                    print("   ", e)
            while not block_cond:
                block_cond = ses.cue("What was audible in the room during this block"
                                     + (" (incl. the no-playback trials)" if a.silence_episodes else "")
                                     + "? e.g. 'chickens outside, chopping at times' (required text)", ask=True)
            for it in played:
                if a.flag_mode == "room":
                    it.update({"condition": "not_flagged", "condition_note": "no per-clip flags (amendment 3)"})
                    continue
                ob = order.get(it["clip_id"]) in obs
                it.update({"condition": "obscured" if ob else "not_reported_obscured",
                           "condition_note": "end-of-block flag" if ob else ""})
            for it in ses.accepted + ses.rejected:
                if it["clip_id"].startswith(("ambient:", "silence:")):
                    it.update({"condition": "ambient", "condition_note": block_cond})
            cmap = {it["clip_id"]: it["condition"] for it in ses.accepted}
            COND = [cmap.get(m_[0], "unflagged") for m_ in meta]
        out = ROOT / "ml" / "data" / "device" / a.session
        out.mkdir(parents=True, exist_ok=True)
        m = np.array(meta, dtype=object)
        np.savez_compressed(out / "features.npz", X=np.array(X, np.float32), y=np.array(y, np.int8),
                            clip=m[:, 0].astype(str), group=m[:, 1].astype(str), category=m[:, 2].astype(str),
                            window=m[:, 3].astype(int), contained=np.array(CONT), tau_rel=np.array(TAU, np.float64),
                            label_rule=np.array("cry=1 only if contained (capture_training.contained_window); "
                                                "cry -1 = excluded; non-cry 0"),
                            feature_version=np.array(a.feature_version), condition=np.array(COND, dtype=str),
                            block_conditions=np.array(block_cond),
                            trial_conditions=np.array(__import__("json").dumps(
                                {it["clip_id"]: [it.get("condition"), it.get("condition_note")]
                                 for it in ses.accepted + ses.rejected})),
                            distance_cm=np.array(setup.get("distance_cm")), volume_pct=np.array(a.expect_volume))
        chk = np.load(out / "features.npz")
        if chk["X"].shape != (len(X), 72) or not np.isfinite(chk["X"]).all():
            raise SystemExit("STOP: saved feature file failed verification")
        n_cry_clips = sum(1 for it in ses.accepted if it["label"] == "cry" and it.get("contained", 0) > 0)
        n_non_clips = sum(1 for it in ses.accepted if it["label"] != "cry")
        listed_cry = sum(1 for r in rows if r["label"] == "cry")
        ok = ses.finish(required=max(0, len(rows) + a.silence_episodes - 5),
                        extra={"windows": len(X), "cry_windows": int(sum(1 for v in y if v == 1)), "noncry_windows": int(sum(1 for v in y if v == 0)),
                               "accepted_cry_clips": n_cry_clips, "accepted_noncry_clips": n_non_clips,
                               "cry_windows_contained": int(sum(1 for v in y if v == 1)),
                               "cry_windows_excluded": int(sum(1 for v in y if v == -1)),
                               "features": str(out / "features.npz"), "stopped": stopped, "setup": setup,
                               "feature_version": a.feature_version, "block_conditions": block_cond,
                               "noplay_category": a.noplay_category,
                               "flags": {c: sum(1 for it in ses.accepted + ses.rejected if it.get("condition") == c)
                                         for c in ("none", "audible", "obscured", "not_reported_obscured", "not_flagged", "ambient", "unflagged")},
                               "flag_mode": a.flag_mode if a.flag_conditions else None, "setup_reused_from": a.reuse_setup},
                        ok=stopped is None and n_cry_clips >= 0.75 * listed_cry and any(v == 1 for v in y))
    finally:
        pass
    if ok and a.train:
        pio = str(pathlib.Path.home() / ".platformio/penv/Scripts/pio.exe")
        # retrain (validation-only selection) -> export C header -> feature/parity tests -> firmware builds.
        # Freezing is a separate, deliberate step (ml/freeze.py) once development decisions are settled.
        for cmd in ([sys.executable, "ml/train.py", "--device-session", a.session],
                    [sys.executable, "-m", "pytest", "-q", "ml/tests"],
                    [pio, "run", "-e", "main"], [pio, "run", "-e", "net"]):
            print("$", " ".join(cmd))
            if subprocess.run(cmd, cwd=ROOT).returncode != 0:
                print("STOP: offline pipeline step failed")
                return 1
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
