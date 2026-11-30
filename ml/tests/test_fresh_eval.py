"""Evaluation runner on SYNTHETIC fixtures only: generated tones, noise, manifests, candidates and split names.

No project audio, cached score, project split file, fresh dataset or hardware capture is read. The real feature
extractor, YAMNet and deployed model run only on generated audio.
"""
import csv
import hashlib
import json
import pathlib
import sys
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ML / "fresh_eval"), str(ML / "c6"), str(ML / "c2"), str(ML)]
import runner as rn  # noqa: E402

try:
    PRE, RUNTIME = rn.fingerprint(), rn.runtime()
except (ImportError, rn.Refused) as e:                      # the model folder and LiteRT are outside the repository
    pytest.skip(f"local evaluation components unavailable: {e}", allow_module_level=True)

CRY_YAMNET = "yamnet_logit:Baby cry, infant cry"
DEV = {"clean": dict(tp=126, cries=148, fp=13, noncry=927), "quiet": dict(tp=89, cries=148, fp=23, noncry=927)}


def h(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def tone(seed, seconds=2.5, amp=0.2, rate=16000):
    t = np.arange(int(seconds * rate)) / rate
    noise = np.random.default_rng(seed).normal(0, amp / 10, len(t))
    return (amp * np.sin(2 * np.pi * (300 + 40 * seed) * t) + noise).astype(np.float32)


class Fixture:
    """A complete synthetic evaluation in a temporary folder."""

    def __init__(self, tmp, n_cry=4, n_non=5):
        self.tmp, self.rows, self.manifest = tmp, {"cry": [], "noncry": []}, {}
        for role, n in (("cry", n_cry), ("noncry", n_non)):
            (tmp / role).mkdir()
            for i in range(n):
                seed, cid = i + (0 if role == "cry" else 50), f"{role}-{i}"
                sf.write(tmp / role / f"{i}.wav", tone(seed), 16000, subtype="PCM_16")
                self.rows[role].append(dict(
                    clip_id=cid, group=f"fresh:{cid}", infant_id=f"baby-{i}" if role == "cry" else "", label=role,
                    category="cry" if role == "cry" else ("cat" if i % 2 else "speech"), path=f"{i}.wav",
                    sha256=h(tmp / role / f"{i}.wav"), source="synthetic", source_id=cid, licence="none (generated)",
                    label_evidence="generated fixture", excerpt_label_verified="yes", joined="no"))
        (tmp / "protocol.md").write_text("synthetic protocol")
        self.dev(DEV)
        self.cand = dict(schema="bca182-candidate-1", name="synthetic", frozen_utc="2026-11-01T00:00:00+00:00",
                         kind="window_linear", inputs=[CRY_YAMNET], mean=[0.0], scale=[1.0], coef=[1.0], intercept=0.0,
                         rule="max", threshold=0.5, preprocessing={"version": PRE["version"], "sha256": PRE["sha256"]},
                         protocol={"file": "protocol.md", "sha256": h(tmp / "protocol.md")},
                         development={"results_file": "dev.json", "results_sha256": h(tmp / "dev.json"), "arm": "c"})

    def dev(self, counts):
        (self.tmp / "dev.json").write_text(json.dumps({"arms": {"c": counts}}))

    def write(self):
        for role, rows in self.rows.items():
            self.manifest[role] = self.tmp / f"{role}.csv"
            with open(self.manifest[role], "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=rn.COLUMNS)
                w.writeheader()
                w.writerows(rows)
        (self.tmp / "candidate.json").write_text(json.dumps(self.cand))

    def lock_args(self, out="eval.lock.json", **changes):
        a = dict(candidate=self.tmp / "candidate.json", candidate_sha256=h(self.tmp / "candidate.json"),
                 out=self.tmp / out)
        for role in ("cry", "noncry"):
            a |= {f"{role}_manifest": self.manifest[role], f"{role}_sha256": h(self.manifest[role]),
                  f"{role}_root": self.tmp / role}
        return SimpleNamespace(**(a | changes))

    def lock(self, out="eval.lock.json"):
        self.write()
        rn.make_lock(self.lock_args(out))
        return self.tmp / out, h(self.tmp / out)


class FakeBackend:
    """Preset scores by clip ID. It receives no label and records what it scores."""
    scores, calls, fail_on = {}, [], None

    def __init__(self, cand, reference):
        pass

    def score(self, excerpt, clip_id):
        assert excerpt.shape == (33600,)
        if clip_id == FakeBackend.fail_on:
            raise KeyboardInterrupt
        if clip_id != "synthetic-self-test":
            FakeBackend.calls.append(clip_id)
        c, r = FakeBackend.scores.get(clip_id, (0.1, 0.1))
        return {cond: {"candidate": c, rn.REF: r} for cond in rn.CONDS}

    def close(self):
        pass


@pytest.fixture
def fx(tmp_path, monkeypatch):
    splits = tmp_path / "splits.json"
    splits.write_text(json.dumps({"clips": [{"clip_id": "old-clip", "group": "Old:Group"},
                                            {"clip_id": "old-esc", "group": "esc50:4242"}]}))
    monkeypatch.setattr(rn, "PROJECT_SPLITS", splits)
    monkeypatch.setattr(rn, "BASE", tmp_path / "reports")
    monkeypatch.setattr(rn, "local_file", lambda v: tmp_path / v)
    monkeypatch.setattr(rn, "fingerprint", lambda: PRE)
    monkeypatch.setattr(rn, "runtime", lambda: RUNTIME)
    FakeBackend.scores, FakeBackend.calls, FakeBackend.fail_on = {}, [], None
    return Fixture(tmp_path)


def codes(exc):
    return {f["code"] for f in exc.value.flags}


# ------------------------------------------------------------------ arithmetic
def test_gate_counts_are_exact_and_match_the_handoff():
    assert rn.limits("clean", 148, 927) == {"min_detected": 126, "max_false_alerts": 13}
    assert rn.limits("quiet", 148, 927) == {"min_detected": 89, "max_false_alerts": 23}
    assert rn.limits("clean", 20, 200) == {"min_detected": 17, "max_false_alerts": 3}        # exact boundaries
    assert rn.limits("quiet", 5, 40) == {"min_detected": 3, "max_false_alerts": 1}
    assert rn.limits("clean", 1, 66)["max_false_alerts"] == 0


def test_wilson_intervals_match_known_values():
    lo, hi = rn.wilson(82, 148)
    assert abs(lo - 0.473612) < 1e-5 and abs(hi - 0.631761) < 1e-5
    assert rn.wilson(0, 253)[0] == 0.0 and rn.wilson(0, 253)[1] <= 0.015 < rn.wilson(0, 252)[1]
    assert rn.wilson(0, 150)[1] <= 0.025 < rn.wilson(0, 149)[1]
    assert rn.wilson(70, 100)[0] >= 0.60 > rn.wilson(69, 100)[0] and rn.wilson(5, 5)[1] == 1.0
    with pytest.raises(ValueError):
        rn.wilson(0, 0)


# ------------------------------------------------------------------ end to end with preset scores
def test_full_run_counts_source_groups_and_reports_every_gate(fx):
    lock, lock_sha = fx.lock()
    rn.check(lock, lock_sha)
    assert not FakeBackend.calls and not (rn.BASE / "used").exists()                  # check never scores
    FakeBackend.scores = {"cry-0": (0.9, 0.95), "cry-1": (0.5, 0.94), "cry-2": (0.8, 0.1), "cry-3": (0.9, 0.1),
                          "noncry-1": (0.2, 0.94)}
    res = rn.run(lock, lock_sha, FakeBackend)
    cand, ref = res["arms"]["candidate"], res["arms"][rn.REF]
    assert res["candidate_passes"] and cand["passes_all_gates"] and not ref["passes_all_gates"]
    for cond, need in (("clean", 4), ("quiet", 3)):
        c, r = cand["conditions"][cond], ref["conditions"][cond]
        assert (c["detected_groups"], c["cry_groups"], c["min_detected"]) == (4, 4, need)           # 0.5 >= 0.5 alerts
        assert (c["false_alert_groups"], c["noncry_groups"], c["max_false_alerts"]) == (0, 5, 0)
        assert (r["detected_groups"], r["false_alert_groups"]) == (2, 1)                            # 0.94 >= 0.94 alerts
        assert r["gates"] == {"recall": False, "false_alerts": False} and r["false_alert_categories"] == {"cat": 1}
        assert c["recall_wilson95"] == rn.wilson(4, 4) and r["false_alert_wilson95"] == rn.wilson(1, 5)
        assert not c["whole_interval_within_limit"]["false_alerts"]                  # passing a gate is not proof
        assert res["paired"][f"{cond}_cries"] == {"only_candidate": 2, "only_reference": 0}
        assert res["paired"][f"{cond}_false_alerts"] == {"only_candidate": 0, "only_reference": 1}
    assert len(res["groups"]) == 9 and len({g["group"] for g in res["groups"]}) == 9
    saved = json.loads((rn.run_dir(lock_sha) / "results.json").read_text())
    assert saved == res and saved["lock_sha256"] == lock_sha and len(FakeBackend.calls) == 9


def test_results_refuse_duplicate_groups_and_one_sided_sets():
    row = lambda i, role: {"clip_id": f"{role}{i}", "group": f"G {i}", "role": role, "category": "x"}  # noqa: E731
    s = {c: {"candidate": 0.9, rn.REF: 0.9} for c in rn.CONDS}
    rows = [row(1, "cry"), row(2, "noncry")]
    thr = {"candidate": 0.5, rn.REF: 0.94}
    scores = {r["clip_id"]: s for r in rows}
    out = rn.summarize(rows, scores, thr)
    assert out["arms"]["candidate"]["conditions"]["clean"]["false_alert_groups"] == 1
    with pytest.raises(rn.Refused, match="duplicate source group"):
        rn.summarize([rows[0], rows[1] | {"group": "g  1"}], scores, thr)
    with pytest.raises(rn.Refused, match="both cry and non-cry"):
        rn.summarize(rows[:1], scores, thr)


# ------------------------------------------------------------------ candidate, threshold and preprocessing
@pytest.mark.parametrize("change, message", [
    ({"threshold": None}, "threshold"), ({"threshold": 1.0}, "threshold"), ({"threshold": True}, "threshold"),
    ({"rule": "mean"}, "rule"), ({"kind": "python"}, "window_linear"), ({"extra": 1}, "keys"),
    ({"frozen_utc": "2026-11-01T00:00:00"}, "frozen_utc"), ({"frozen_utc": "2999-01-01T00:00:00+00:00"}, "frozen_utc"),
    ({"coef": [1.0, 2.0]}, "coef"), ({"scale": [0.0]}, "scale"), ({"inputs": ["label"]}, "unknown input"),
    ({"inputs": ["bmfeat1"]}, "72 finite"),
    ({"preprocessing": {"version": "BCA182-PRE-0", "sha256": PRE["sha256"]}}, "preprocessing"),
    ({"preprocessing": {"version": PRE["version"], "sha256": "0" * 64}}, "preprocessing")])
def test_lock_refuses_an_incomplete_or_mismatched_candidate(fx, change, message):
    fx.cand |= change
    with pytest.raises(rn.Refused, match=message):
        fx.lock()
    assert not (fx.tmp / "eval.lock.json").exists()


@pytest.mark.parametrize("cond, key, value", [("quiet", "tp", 88), ("clean", "tp", 125), ("clean", "fp", 14),
                                              ("quiet", "fp", 24)])
def test_lock_refuses_a_candidate_that_failed_any_development_gate(fx, cond, key, value):
    fx.dev(DEV | {cond: DEV[cond] | {key: value}})
    fx.cand["development"]["results_sha256"] = h(fx.tmp / "dev.json")
    with pytest.raises(rn.Refused, match=f"did not pass the {cond} development gates"):
        fx.lock()


def test_lock_refuses_changed_evidence_non_finite_values_and_repeated_keys(fx):
    (fx.tmp / "protocol.md").write_text("edited later")
    with pytest.raises(rn.Refused, match="protocol hash mismatch"):
        fx.lock()
    for text in ('{"a": NaN}', '{"a": 1, "a": 2}', "{"):
        with pytest.raises(rn.Refused, match="strict JSON"):
            rn.parse_json(text.encode(), "candidate")


def test_lock_requires_both_manifest_hashes_and_never_overwrites(fx):
    fx.write()
    for field in ("candidate_sha256", "cry_sha256", "noncry_sha256"):
        with pytest.raises(rn.Refused, match="hash mismatch"):
            rn.make_lock(fx.lock_args(**{field: "0" * 64}))
        with pytest.raises(rn.Refused, match="64 lowercase"):
            rn.make_lock(fx.lock_args(**{field: ""}))
    rn.make_lock(fx.lock_args())
    with pytest.raises(rn.Refused, match="already exists"):
        rn.make_lock(fx.lock_args())
    with pytest.raises(SystemExit):
        rn.main(["run", "--lock", str(fx.tmp / "eval.lock.json")])                    # the lock hash is required


# ------------------------------------------------------------------ manifest flags (no audio opened)
@pytest.mark.parametrize("edit, code", [
    (lambda R: R["cry"][1].update(group=" FRESH:CRY-0 "), "duplicate_group"),
    (lambda R: R["noncry"][0].update(group="fresh:cry-0"), "duplicate_group"),
    (lambda R: R["cry"][1].update(infant_id="Baby-0"), "duplicate_infant"),
    (lambda R: R["noncry"][0].update(clip_id="CRY-0"), "duplicate_clip_id"),
    (lambda R: R["noncry"][0].update(sha256=R["cry"][0]["sha256"]), "duplicate_file_hash"),
    (lambda R: R["cry"][1].update(source_id="cry-0"), "duplicate_source_item"),
    (lambda R: R["cry"][0].update(group="old:group"), "project_overlap"),
    (lambda R: R["noncry"][0].update(clip_id="OLD-CLIP"), "project_overlap"),
    (lambda R: R["noncry"][0].update(source="Freesound", source_id="4242"), "project_overlap"),
    (lambda R: R["cry"][0].update(infant_id=""), "missing_value"),
    (lambda R: R["noncry"][0].update(licence=" "), "missing_value"),
    (lambda R: R["noncry"][0].update(label="cry"), "wrong_label"),
    (lambda R: R["cry"][0].update(sha256="abc"), "invalid_sha256"),
    (lambda R: R["cry"][0].update(excerpt_label_verified="no"), "excerpt_label_not_verified"),
    (lambda R: R["cry"][0].update(joined="yes"), "joined_audio")])
def test_manifest_problems_are_flagged_before_audio_is_opened(fx, monkeypatch, edit, code):
    monkeypatch.setattr(rn, "audit_audio", lambda *a: pytest.fail("audio was opened"))
    edit(fx.rows)
    with pytest.raises(rn.Refused) as e:
        fx.lock()
    assert code in codes(e) and not (fx.tmp / "eval.lock.json").exists()


def test_bad_csv_structure_is_refused():
    head = ",".join(rn.COLUMNS)
    for text in (head, head.replace("group,", "") + "\n" + ",".join("x" * 12), head + "\na,b",
                 head + "," + "group\n" + ",".join("x" * 14), head + ",role\n" + ",".join("x" * 14)):
        with pytest.raises(rn.Refused):
            rn.read_manifest(text.encode(), "cry")
    with pytest.raises(rn.Refused, match="UTF-8"):
        rn.read_manifest(b"\xff\xfe\x00", "cry")


# ------------------------------------------------------------------ audio file flags
def refused_run(fx):
    lock, lock_sha = fx.lock()
    with pytest.raises(rn.Refused) as e:
        rn.run(lock, lock_sha, FakeBackend)
    assert not FakeBackend.calls and not (rn.BASE / "used").exists() and not rn.run_dir(lock_sha).exists()
    return codes(e)


def test_file_mismatch_missing_file_and_path_escape_stop_before_scoring(fx):
    sf.write(fx.tmp / "cry" / "0.wav", tone(99), 16000, subtype="PCM_16")              # changed after the manifest
    (fx.tmp / "cry" / "1.wav").unlink()
    fx.rows["noncry"][0]["path"] = "../cry/2.wav"
    fx.rows["noncry"][1]["path"] = str(fx.tmp / "noncry" / "1.wav")
    assert refused_run(fx) == {"file_hash_mismatch", "missing_file", "path_outside_root"}


def test_short_silent_unreadable_and_reencoded_audio_is_flagged(fx):
    def put(role, i, name, data, **kw):
        sf.write(fx.tmp / role / name, data, 16000, **kw)
        fx.rows[role][i].update(path=name, sha256=h(fx.tmp / role / name))
    put("cry", 0, "short.wav", tone(1, seconds=2.0), subtype="PCM_16")
    put("cry", 1, "silent.wav", np.zeros(40000, np.float32), subtype="PCM_16")
    put("noncry", 0, "copy.flac", sf.read(fx.tmp / "noncry" / "1.wav", dtype="int16")[0], subtype="PCM_16")
    (fx.tmp / "noncry" / "bad.wav").write_bytes(b"not audio")
    fx.rows["noncry"][2].update(path="bad.wav", sha256=h(fx.tmp / "noncry" / "bad.wav"))
    assert refused_run(fx) == {"audio_ineligible", "audio_unreadable", "duplicate_decoded_audio"}


def test_sound_after_the_first_five_seconds_does_not_make_a_clip_eligible(fx):
    x = np.r_[np.zeros(5 * 16000, np.float32), tone(7)]
    sf.write(fx.tmp / "cry" / "0.wav", x, 16000, subtype="PCM_16")
    fx.rows["cry"][0]["sha256"] = h(fx.tmp / "cry" / "0.wav")
    assert refused_run(fx) == {"audio_ineligible"}


def test_sealed_folders_are_flagged_without_opening_the_file(fx, monkeypatch):
    lock, lock_sha = fx.lock()
    monkeypatch.setattr(rn, "SEALED", (fx.tmp / "cry",))
    opened, real = [], rn.sha
    monkeypatch.setattr(rn, "sha", lambda p: opened.append(pathlib.Path(p)) or real(p))
    with pytest.raises(rn.Refused) as e:
        rn.run(lock, lock_sha, FakeBackend)
    assert codes(e) == {"sealed_path"} and not any(p.parent == fx.tmp / "cry" for p in opened)


# ------------------------------------------------------------------ locked inputs, single use and interruptions
def test_run_refuses_any_locked_input_that_changed(fx, monkeypatch):
    lock, lock_sha = fx.lock()
    with pytest.raises(rn.Refused, match="lock hash mismatch"):
        rn.run(lock, "0" * 64, FakeBackend)
    for target, message in ((fx.tmp / "candidate.json", "candidate hash mismatch"),
                            (fx.manifest["cry"], "cry manifest hash mismatch"),
                            (fx.manifest["noncry"], "noncry manifest hash mismatch"),
                            (fx.tmp / "dev.json", "development results hash mismatch"),
                            (fx.tmp / "splits.json", "project_splits")):
        original = target.read_bytes()
        target.write_bytes(original + b" ")
        with pytest.raises(rn.Refused, match=message):
            rn.run(lock, lock_sha, FakeBackend)
        target.write_bytes(original)
    for name, value, message in (("runtime", lambda: RUNTIME | {"numpy": "0"}, "runtime"),
                                 ("GATES", {c: dict(g, recall_min="0.1") for c, g in rn.GATES.items()}, "gates"),
                                 ("fingerprint", lambda: PRE | {"sha256": "1" * 64}, "preprocessing")):
        with monkeypatch.context() as m:
            m.setattr(rn, name, value)
            with pytest.raises(rn.Refused, match=f"changed since the lock was made: .*{message}"):
                rn.run(lock, lock_sha, FakeBackend)
    assert not FakeBackend.calls and not (rn.BASE / "used").exists()


def test_scored_data_cannot_be_used_again_by_the_same_or_another_lock(fx):
    lock, lock_sha = fx.lock()
    rn.run(lock, lock_sha, FakeBackend)
    with pytest.raises(rn.Refused, match="results already exist"):
        rn.run(lock, lock_sha, FakeBackend)
    fx.cand["threshold"] = 0.4                                                        # retuned candidate
    for role in ("cry", "noncry"):
        for r in fx.rows[role]:
            if r["clip_id"] not in ("cry-0", "noncry-0"):
                new = f"new-{r['clip_id']}"
                path = fx.tmp / role / f"{new}.wav"
                sf.write(path, tone(200 + len(new) * 10 + int(r["clip_id"][-1]) + (role == "cry") * 50), 16000)
                r.update(clip_id=new, group=new, source_id=new, path=path.name, sha256=h(path),
                         infant_id=new if role == "cry" else "")
    fx.rows["cry"][0].update(clip_id="renamed", group="renamed", source_id="renamed", infant_id="renamed")
    fx.rows["noncry"][0].update(clip_id="renamed-2", source_id="renamed-2")
    lock2, sha2 = fx.lock("second.lock.json")
    with pytest.raises(rn.Refused) as e:
        rn.run(lock2, sha2, FakeBackend)
    hits = {f["clips"][0]: f["detail"] for f in e.value.flags if f["code"] == "already_evaluated"}
    assert set(hits) == {"renamed", "renamed-2"} and hits["renamed"].startswith("file ")   # renaming is not enough
    assert len(FakeBackend.calls) == 9


def test_interrupted_run_marks_data_used_and_resumes_without_rescoring(fx):
    lock, lock_sha = fx.lock()
    FakeBackend.fail_on = "cry-2"
    with pytest.raises(KeyboardInterrupt):
        rn.run(lock, lock_sha, FakeBackend)
    out = rn.run_dir(lock_sha)
    assert (rn.BASE / "used" / f"{lock_sha}.json").exists() and not (out / "results.json").exists()
    with open(out / "scores.jsonl", "ab") as f:
        f.write(b'{"lock": "cut off')                                                 # unfinished last line
    FakeBackend.fail_on = None
    rn.run(lock, lock_sha, FakeBackend)
    assert sorted(FakeBackend.calls) == sorted(r["clip_id"] for R in fx.rows.values() for r in R)
    assert len((out / "scores.jsonl").read_text().splitlines()) == 9


def test_tampered_checkpoint_or_used_record_is_refused(fx):
    lock, lock_sha = fx.lock()
    FakeBackend.fail_on = "cry-1"
    with pytest.raises(KeyboardInterrupt):
        rn.run(lock, lock_sha, FakeBackend)
    FakeBackend.fail_on = None
    scores, marker = rn.run_dir(lock_sha) / "scores.jsonl", rn.BASE / "used" / f"{lock_sha}.json"
    original = scores.read_bytes()
    scores.write_bytes(original.replace(b"fresh:cry-0", b"fresh:cry-9"))
    with pytest.raises(rn.Refused, match="checkpoint does not match"):
        rn.run(lock, lock_sha, FakeBackend)
    scores.write_bytes(original)
    record = marker.read_bytes()
    marker.write_bytes(record.replace(b"fresh:cry-0", b"fresh:cry-9"))
    with pytest.raises(rn.Refused, match="used-data record does not match"):
        rn.run(lock, lock_sha, FakeBackend)
    marker.unlink()
    with pytest.raises(rn.Refused, match="without a used-data record"):
        rn.run(lock, lock_sha, FakeBackend)
    assert FakeBackend.calls == ["cry-0"]


def test_change_during_scoring_blocks_the_results(fx):
    lock, lock_sha = fx.lock()

    class Swaps(FakeBackend):
        def score(self, excerpt, clip_id):
            if clip_id == "cry-0":
                sf.write(fx.tmp / "cry" / "1.wav", tone(77), 16000, subtype="PCM_16")
            return super().score(excerpt, clip_id)
    with pytest.raises(rn.Refused, match="cry-1.*hash mismatch"):
        rn.run(lock, lock_sha, Swaps)

    class EditsCandidate(FakeBackend):
        def close(self):
            (fx.tmp / "candidate.json").write_text("{}")
    sf.write(fx.tmp / "cry" / "1.wav", tone(1), 16000, subtype="PCM_16")               # restore the exact file
    with pytest.raises(rn.Refused, match="candidate hash mismatch"):
        rn.run(lock, lock_sha, EditsCandidate)
    assert not (rn.run_dir(lock_sha) / "results.json").exists()


def test_failed_self_test_does_not_use_up_the_data(fx):
    lock, lock_sha = fx.lock()

    class Unstable(FakeBackend):
        n = 0

        def score(self, excerpt, clip_id):
            Unstable.n += 1
            return {c: {"candidate": 0.1 * Unstable.n, rn.REF: 0.1} for c in rn.CONDS}
    with pytest.raises(rn.Refused, match="self-test"):
        rn.run(lock, lock_sha, Unstable)
    assert not (rn.BASE / "used").exists()


def test_only_one_run_can_be_active(fx):
    lock, lock_sha = fx.lock()
    with rn.only_run():
        with pytest.raises(rn.Refused, match="another evaluation run is active"):
            rn.run(lock, lock_sha, FakeBackend)
    rn.run(lock, lock_sha, FakeBackend)


def test_command_line_returns_two_and_lists_flags_when_refused(fx, capsys):
    fx.rows["cry"][1]["group"] = "fresh:cry-0"
    fx.write()
    a = fx.lock_args()
    argv = ["lock"] + [v for k, val in vars(a).items() for v in ("--" + k.replace("_", "-"), str(val))]
    assert rn.main(argv) == 2
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "refused" and out["flags"][0]["code"] == "duplicate_group"
    assert out["flags"][0]["clips"] == ["cry-0", "cry-1"]


# ------------------------------------------------------------------ real preprocessing and models, generated audio
def test_real_backend_matches_a_direct_calculation_on_generated_audio():
    c6 = rn.load_c6()
    from audio_io import to_pcm
    from featlib import Extractor
    from sim import render
    from test_model_parity_helper import prob
    reference, rng = rn.validate_reference(PRE), np.random.default_rng(3)
    cand = dict(inputs=[CRY_YAMNET, "frozen_logit", "bmfeat1", "yamnet_logit:Speech"], rule="2of3", intercept=0.3,
                mean=rng.normal(size=75).tolist(), scale=(1 + rng.random(75)).tolist(),
                coef=(0.05 * rng.normal(size=75)).tolist())
    x = tone(5)[:33600]
    b = rn.Backend(cand, reference)
    try:
        rn.self_test(b)
        got = b.score(x, "generated-clip")
        assert got == b.score(x, "generated-clip")
        assert np.array_equal(b.condition(x, "a", "quiet"), b.condition(x, "a", "quiet"))
        assert not np.array_equal(b.condition(x, "a", "quiet"), b.condition(x, "b", "quiet"))
        speech, cry = b.model.classes.index("Speech"), b.model.classes.index("Baby cry, infant cry")
        seed = int(hashlib.sha256(b"generated-clip").hexdigest()[:8], 16)
        mixed = render(x, np.random.default_rng(seed), (-64, -59), (-66, -61), pad=False)[0]
        with Extractor() as ext:
            for cond, samples in (("clean", x), ("quiet", mixed)):
                pcm = to_pcm(samples)
                wave, p = pcm.astype(np.float32) / 32768, []
                feats = np.concatenate([ext(pcm[a:a + 16640]) for a in (0, 7680, 15360)])
                # all three windows in one call, as in C6: float32 rounding differs for one-row calls (about 1e-7)
                frozen = np.clip(prob(reference, feats).astype(float), 1e-6, 1 - 1e-6)
                for i, start in enumerate((0, 7680, 15360)):
                    w = wave[start:start + 15600]
                    gain = min(10 ** 1.5, 0.98 / float(np.max(np.abs(w))))
                    b.model.model.set_tensor(b.model.input["index"], (w * gain).astype(np.float32))
                    b.model.model.invoke()
                    yam = np.clip(b.model.model.get_tensor(b.model.output["index"])[0].astype(float), 1 / 512, 511 / 512)
                    z = np.r_[np.log(yam[cry] / (1 - yam[cry])), np.log(frozen[i] / (1 - frozen[i])), feats[i],
                              np.log(yam[speech] / (1 - yam[speech]))]
                    p.append(1 / (1 + np.exp(-(((z - cand["mean"]) / cand["scale"]) @ np.array(cand["coef"]) + 0.3))))
                assert abs(got[cond]["candidate"] - sorted(p)[1]) < 1e-9
                deployed = prob(reference, ext(pcm))
                assert len(deployed) == 2 and abs(got[cond][rn.REF] - float(min(deployed))) < 1e-9   # 2-of-3: both
        assert c6.STARTS == (0, 7680, 15360)
    finally:
        b.close()
    with pytest.raises(rn.Refused, match="unknown YAMNet class"):
        rn.Backend(cand | {"inputs": ["yamnet_logit:Not a class"]}, reference)


def test_real_end_to_end_commands_on_generated_audio(fx):
    lock, lock_sha = fx.lock()
    args = ["--lock", str(lock), "--lock-sha256", lock_sha]
    assert rn.main(["check", *args]) == 0 and not (rn.BASE / "used").exists()
    assert rn.main(["run", *args]) == 0
    res = json.loads((rn.run_dir(lock_sha) / "results.json").read_text())
    assert rn.main(["run", *args]) == 2
    assert len(res["groups"]) == 9 and all(rn.valid_scores(g["scores"]) for g in res["groups"])
    assert res["preprocessing"] == {"version": "BCA182-PRE-1", "sha256": PRE["sha256"]}


def test_fingerprint_covers_the_spec_and_every_component(monkeypatch):
    assert set(PRE["components"]) == set(rn.components(rn.load_c6())) and len(PRE["components"]) == 11
    assert rn.fingerprint()["sha256"] == PRE["sha256"]
    with monkeypatch.context() as m:
        m.setitem(rn.SPEC, "gain", "changed")
        assert rn.fingerprint()["sha256"] != PRE["sha256"]
    with monkeypatch.context() as m:
        m.setitem(rn.SPEC, "yamnet_span", 1)
        with pytest.raises(rn.Refused, match="do not match"):
            rn.fingerprint()


def test_candidate_evidence_must_be_inside_the_project():
    with pytest.raises(rn.Refused, match="outside the project"):
        rn.local_file("../somewhere/results.json")
