"""One-time evaluation on fresh cry and non-cry source groups. Handoff: ml/fresh_eval/HANDOFF.md.

  fingerprint                                      preprocessing identity to embed when a candidate is frozen (no data)
  lock  --candidate F --candidate-sha256 H --cry-manifest F --cry-sha256 H --cry-root D
        --noncry-manifest F --noncry-sha256 H --noncry-root D --out LOCK        metadata only, no audio opened
  check --lock LOCK --lock-sha256 H                hashes, duplicates and eligibility; no model is loaded
  run   --lock LOCK --lock-sha256 H                check again, then score ONCE

Everything fails closed: any flag stops the command (exit code 2) before a model sees evaluation audio.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import datetime as dt
import hashlib
import io
import json
import math
import msvcrt
import os
import pathlib
import platform
import sys
from fractions import Fraction

sys.dont_write_bytecode = True
import numpy as np  # noqa: E402

ML = pathlib.Path(__file__).resolve().parents[1]
ROOT = ML.parent
BASE = ML / "reports" / "fresh_eval"                 # run folders and the permanent used-data ledger
PROJECT_SPLITS = ML / "manifest" / "splits.json"     # group and clip NAMES only; no reserved audio is opened
SEALED = tuple(ROOT / p for p in ("evidence", "ml/data/device", "ml/data/cache"))

PREPROCESSING_VERSION = "BCA182-PRE-1"
CONDS = ("clean", "quiet")
GATES = {"clean": {"recall_min": "0.85", "false_alert_max": "0.015"},
         "quiet": {"recall_min": "0.60", "false_alert_max": "0.025"}}
REF = "deployed_reference"
REFERENCE = {"name": REF, "model_id": "cry-a021629081", "threshold": 0.94, "rule": "2-of-3"}
SPEC = {"version": PREPROCESSING_VERSION, "sample_rate": 16000, "load_max_seconds": 5.0, "channels": "mean to mono",
        "resample": "scipy resample_poly", "pcm": "int16 via audio_io.to_pcm", "excerpt_samples": 33600,
        "excerpt_rule": "c6.excerpt: loudest 2.1 s, 0.05 s steps, clip peak >= 1e-4", "window_starts": [0, 7680, 15360],
        "feature_span": 16640, "yamnet_span": 15600, "gain": "per window, label-blind: min(10^1.5, 0.98 / peak)",
        "conditions": {"clean": None, "quiet": [[-64, -59], [-66, -61]]},
        "quiet_render": "sim.render(pad=False), seed = int(sha256(clip_id)[:8], 16)",
        "frozen_logit_eps": 1e-6, "yamnet_logit_eps": 1 / 512,
        "reference": "model.json on the excerpt with the deployed 16384-sample hop, then benchmark.window_score"}
COLUMNS = ("clip_id", "group", "infant_id", "label", "category", "path", "sha256", "source", "source_id", "licence",
           "label_evidence", "excerpt_label_verified", "joined")
CANDIDATE_KEYS = {"schema", "name", "frozen_utc", "kind", "inputs", "mean", "scale", "coef", "intercept", "rule",
                  "threshold", "preprocessing", "protocol", "development"}


class Refused(Exception):
    def __init__(self, message, flags=()):
        super().__init__(message)
        self.flags = list(flags)


# ------------------------------------------------------------------ hashing and strict JSON
def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def is_sha(value):
    return isinstance(value, str) and len(value) == 64 and set(value) <= set("0123456789abcdef")


def parse_json(data, what):
    def bad(value):
        raise ValueError(f"non-finite number {value}")

    def unique(pairs):
        if len({k for k, _ in pairs}) != len(pairs):
            raise ValueError("repeated key")
        return dict(pairs)
    try:
        return json.loads(data.decode("utf-8"), parse_constant=bad, object_pairs_hook=unique)
    except ValueError as e:
        raise Refused(f"{what} is not valid strict JSON: {e}") from None


def read_pinned(path, expected, what):
    """Read a file once and return the bytes whose hash was checked."""
    path = pathlib.Path(path)
    if not is_sha(expected):
        raise Refused(f"{what}: expected SHA-256 must be 64 lowercase hex characters")
    if not path.is_file():
        raise Refused(f"{what} not found: {path}")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise Refused(f"{what} hash mismatch: {path}")
    return data


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def write_new(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "x", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(obj, indent=1, allow_nan=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
    except FileExistsError:
        raise Refused(f"file already exists: {path}") from None


@contextlib.contextmanager
def only_run():
    """One evaluation at a time across all locks. Windows releases this lock if the process stops."""
    BASE.mkdir(parents=True, exist_ok=True)
    with open(BASE / "run.lock", "a+b") as f:
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise Refused("another evaluation run is active") from None
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


# ------------------------------------------------------------------ preprocessing and runtime identity
def load_c6():
    """Import the C6 helpers and prove that they match SPEC and come from the files that are hashed."""
    for p in (str(ML / "c6"), str(ML / "c2"), str(ML)):
        if p not in sys.path:
            sys.path.insert(0, p)
    import audio_io
    import c6
    import featlib
    import sim
    import test_model_parity_helper as helper
    same = (c6.bm.RATE == audio_io.FS == sim.FS == SPEC["sample_rate"] and c6.EXCERPT == SPEC["excerpt_samples"]
            and list(c6.STARTS) == SPEC["window_starts"] and c6.SPAN_F == SPEC["feature_span"]
            and c6.SPAN_Y == SPEC["yamnet_span"] and c6.GAIN == 10 ** 1.5
            and json.loads(json.dumps(c6.bm.CONDITIONS)) == SPEC["conditions"])
    if not same:
        raise Refused("helper constants do not match the preprocessing specification")
    files = components(c6)
    expect = {audio_io: "ml/audio_io.py", c6: "ml/c6/c6.py", featlib: "ml/featlib.py", sim: "ml/c2/sim.py",
              helper: "ml/test_model_parity_helper.py", c6.bm: "codex:benchmark.py"}
    for module, name in expect.items():
        if pathlib.Path(module.__file__).resolve() != files[name].resolve():
            raise Refused(f"{module.__name__} was imported from an unexpected file: {module.__file__}")
    return c6


def components(c6):
    rel = ("ml/audio_io.py", "ml/featlib.py", "ml/test_model_parity_helper.py", "ml/c2/sim.py", "ml/c6/c6.py",
           "ml/models/model.json", "src/audio/features.c", "src/audio/features.h", "tools/host/feat_cli.c")
    return {r: ROOT / r for r in rel} | {"codex:benchmark.py": c6.BD / "benchmark.py",
                                         "codex:google.tflite": c6.BD / "models" / "google.tflite"}


def fingerprint():
    body = {"spec": SPEC, "components": {}}
    for name, path in sorted(components(load_c6()).items()):
        if not path.is_file():
            raise Refused(f"preprocessing component missing: {path}")
        body["components"][name] = sha(path)
    return {"version": PREPROCESSING_VERSION, "sha256": digest(body), **body}


def runtime():
    """Exact executables and libraries. Checked at lock time, before scoring and before results are written."""
    import scipy
    import soundfile
    c6 = load_c6()
    import featlib
    if not featlib.EXE.is_file():
        raise Refused(f"feature extractor has not been built: {featlib.EXE}")
    if featlib.EXE.stat().st_mtime < max(p.stat().st_mtime for p in (*featlib.SRCS, ROOT / "src/audio/features.h")):
        raise Refused("feature extractor is older than its source; rebuild it and make a new lock before scoring")
    lite = c6.RT / "ai_edge_litert"
    files = sorted(p for p in lite.rglob("*") if p.suffix in (".py", ".pyd", ".dll") and p.is_file())
    if not files:
        raise Refused(f"LiteRT runtime not found: {lite}")
    return {"python": platform.python_version(), "platform": platform.platform(), "processor": platform.processor(),
            "numpy": np.__version__, "scipy": scipy.__version__, "soundfile": soundfile.__version__,
            "libsndfile": soundfile.__libsndfile_version__, "feat_cli.exe": sha(featlib.EXE),
            "litert": digest({p.relative_to(lite).as_posix(): sha(p) for p in files})}


# ------------------------------------------------------------------ gates, intervals and the frozen candidate
def limits(cond, cries, noncry):
    return {"min_detected": math.ceil(Fraction(GATES[cond]["recall_min"]) * cries),
            "max_false_alerts": math.floor(Fraction(GATES[cond]["false_alert_max"]) * noncry)}


def wilson(k, n, z=1.959963984540054):
    if n <= 0 or not 0 <= k <= n:
        raise ValueError("invalid count")
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [0.0 if k == 0 else max(0.0, c - h), 1.0 if k == n else min(1.0, c + h)]


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def need(ok, why):
    if not ok:
        raise Refused(f"candidate: {why}")


def local_file(value):
    """Evidence files must be inside this project."""
    path = (ROOT / str(value)).resolve()
    need(path.is_relative_to(ROOT.resolve()), f"evidence file is outside the project: {value}")
    return path


def validate_numeric_trees(trees, width):
    need(isinstance(trees, list) and 0 < len(trees) <= 256, "invalid numeric trees")
    for tree in trees:
        need(isinstance(tree, list) and 0 < len(tree) <= 63, "invalid numeric tree node count")
        for index, node in enumerate(tree):
            need(isinstance(node, list) and len(node) == 5, "invalid numeric tree node")
            value, feature, split, left, right = node
            need(number(value) and number(split) and type(feature) is int and -1 <= feature < width,
                 "invalid numeric tree feature or value")
            need(type(left) is int and type(right) is int, "invalid numeric tree child index")
            if feature >= 0:
                need(index < left < len(tree) and index < right < len(tree) and left != right,
                     "numeric tree children must be later distinct nodes")


def numeric_tree_prob(tree_list, intercept, windows):
    from scipy.special import expit
    totals = np.full(len(windows), intercept, dtype=np.float64)
    for tree in tree_list:
        for index, row in enumerate(windows):
            node = tree[0]
            while node[1] >= 0:
                node = tree[node[3] if row[node[1]] <= node[2] else node[4]]
            totals[index] += node[0]
    return expit(totals)


def validate_candidate(data, pre):
    c = parse_json(data, "candidate")
    tree_model = isinstance(c, dict) and c.get("kind") == "window_small_tree"
    keys = CANDIDATE_KEYS - {"mean", "scale", "coef"} | {"trees"} if tree_model else CANDIDATE_KEYS
    need(isinstance(c, dict) and set(c) == keys, f"keys must be exactly {sorted(keys)}")
    need(c["schema"] == "bca182-candidate-1", "unknown schema")
    need(isinstance(c["name"], str) and c["name"].strip() and c["name"] != REF, "invalid name")
    need(c["kind"] in ("window_linear", "window_small_tree"), "unsupported kind; use window_linear or window_small_tree")
    need(c["rule"] in ("max", "2of3"), "rule must be 'max' or '2of3'")
    need(number(c["threshold"]) and 0 < c["threshold"] < 1, "threshold must be between 0 and 1")
    try:
        frozen = dt.datetime.fromisoformat(c["frozen_utc"])
    except (TypeError, ValueError):
        frozen = None
    need(frozen is not None and frozen.tzinfo is not None and frozen <= dt.datetime.now(dt.timezone.utc),
         "frozen_utc must be a past time with a time zone")
    names = c["inputs"]
    need(isinstance(names, list) and names and all(isinstance(n, str) for n in names) and len(set(names)) == len(names),
         "inputs must be a list of unique names")
    for n in names:
        prefixes = ("yamnet_logit:", "yamnet_score:") if tree_model else ("yamnet_logit:",)
        is_yamnet_input = any(n.startswith(prefix) and len(n) > len(prefix) for prefix in prefixes)
        need(n in ("frozen_logit", "bmfeat1") or is_yamnet_input, f"unknown input {n}")
    width = sum(72 if n == "bmfeat1" else 1 for n in names)
    if tree_model:
        validate_numeric_trees(c["trees"], width)
        need(number(c["intercept"]), "intercept must be finite")
    else:
        for k in ("mean", "scale", "coef"):
            need(isinstance(c[k], list) and len(c[k]) == width and all(number(v) for v in c[k]),
                 f"{k} must hold {width} finite numbers")
        need(all(v > 0 for v in c["scale"]) and number(c["intercept"]), "scale must be positive and intercept finite")
    need(c["preprocessing"] == {"version": pre["version"], "sha256": pre["sha256"]},
         "preprocessing version or hash differs from the installed preprocessing")
    p, d = c["protocol"], c["development"]
    need(isinstance(p, dict) and set(p) == {"file", "sha256"}, "protocol needs file and sha256")
    need(isinstance(d, dict) and set(d) == {"results_file", "results_sha256", "arm"} and isinstance(d["arm"], str),
         "development needs results_file, results_sha256 and arm")
    read_pinned(local_file(p["file"]), p["sha256"], "candidate protocol")
    res = parse_json(read_pinned(local_file(d["results_file"]), d["results_sha256"], "development results"),
                     "development results")
    for cond in CONDS:
        try:
            t = res["arms"][d["arm"]][cond]
            tp, cries, fp, noncry = (t[k] for k in ("tp", "cries", "fp", "noncry"))
        except (KeyError, TypeError):
            raise Refused(f"candidate: development results have no {cond} counts for arm {d['arm']!r}") from None
        need(all(type(v) is int for v in (tp, cries, fp, noncry)) and 0 <= tp <= cries and 0 <= fp <= noncry
             and cries > 0 and noncry > 0, f"invalid {cond} development counts")
        lim = limits(cond, cries, noncry)
        need(tp >= lim["min_detected"] and fp <= lim["max_false_alerts"],
             f"{d['arm']} did not pass the {cond} development gates ({tp}/{cries} cries, {fp}/{noncry} false alerts)")
    return c


def validate_reference(pre):
    m = parse_json(read_pinned(ML / "models" / "model.json", pre["components"]["ml/models/model.json"], REF), REF)
    if m.get("model_id") != REFERENCE["model_id"] or m.get("threshold") != REFERENCE["threshold"]:
        raise Refused("deployed reference model ID or threshold has changed")
    return m


# ------------------------------------------------------------------ manifests and audio files
def key(value):
    return " ".join(str(value).split()).casefold()


def flag(flags, code, role, rows, detail):
    flags.append({"code": code, "manifest": role, "clips": sorted(r["clip_id"] for r in rows), "detail": detail})


def roles(rows):
    return "+".join(sorted({r["role"] for r in rows}))


def read_manifest(data, role):
    try:
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error) as e:
        raise Refused(f"{role} manifest is not valid UTF-8 CSV: {e}") from None
    head = reader.fieldnames or []
    if [c for c in COLUMNS if c not in head] or len(set(head)) != len(head) or "role" in head:
        raise Refused(f"{role} manifest needs each of these columns once, and no 'role' column: {', '.join(COLUMNS)}")
    if not rows or any(None in r or None in r.values() for r in rows):
        raise Refused(f"{role} manifest is empty or has rows with the wrong number of fields")
    return [{k: v.strip() for k, v in r.items()} | {"role": role} for r in rows]


def audit_rows(rows):
    """Metadata checks for both manifests together. No audio file is opened."""
    flags = []
    for r in rows:
        missing = [c for c in COLUMNS if not r[c] and not (c == "infant_id" and r["role"] == "noncry")]
        if missing:
            flag(flags, "missing_value", r["role"], [r], ", ".join(missing))
        if r["label"] != r["role"]:
            flag(flags, "wrong_label", r["role"], [r], f"label is {r['label']!r}")
        if not is_sha(r["sha256"]):
            flag(flags, "invalid_sha256", r["role"], [r], "expected 64 lowercase hex characters")
        if r["excerpt_label_verified"] != "yes":
            flag(flags, "excerpt_label_not_verified", r["role"], [r], "must be 'yes' for the exact 2.1 s excerpt")
        if r["joined"] != "no":
            flag(flags, "joined_audio", r["role"], [r], "must be 'no'")
    for code, value in (("duplicate_clip_id", lambda r: key(r["clip_id"])),
                        ("duplicate_group", lambda r: key(r["group"])),
                        ("duplicate_infant", lambda r: key(r["infant_id"])),
                        ("duplicate_file_hash", lambda r: r["sha256"]),
                        ("duplicate_source_item", lambda r: key(r["source"]) + "|" + key(r["source_id"]))):
        seen = {}
        for r in rows:
            if code != "duplicate_infant" or r["infant_id"]:
                seen.setdefault(value(r), []).append(r)
        for v, same in seen.items():
            if len(same) > 1:
                flag(flags, code, roles(same), same, v)
    clips = json.loads(PROJECT_SPLITS.read_text(encoding="utf-8"))["clips"]
    groups, ids = {key(c["group"]) for c in clips}, {key(c["clip_id"]) for c in clips}
    for r in rows:
        if key(r["group"]) in groups or key(r["clip_id"]) in ids:
            flag(flags, "project_overlap", r["role"], [r], "group or clip ID is already in the project manifest")
        elif key(r["source"]) == "freesound" and key("esc50:" + r["source_id"]) in groups:
            flag(flags, "project_overlap", r["role"], [r], "Freesound ID matches an ESC-50 source group")
    return flags


def audio_path(root, row):
    """Resolved path inside the manifest's audio root, or None."""
    rel, root = pathlib.PurePath(row["path"]), pathlib.Path(root).resolve()
    path = (root / rel).resolve()
    return path if row["path"] and not rel.anchor and path != root and path.is_relative_to(root) else None


def load_excerpt(path, expected):
    """Hash, decode, hash again. Returns (decoded PCM hash, 2.1 s excerpt or None)."""
    c6 = load_c6()
    import audio_io
    if sha(path) != expected:
        raise ValueError("file hash mismatch")
    x = audio_io.load(str(path), max_seconds=SPEC["load_max_seconds"])
    if sha(path) != expected:
        raise ValueError("file changed while it was being read")
    if not len(x) or not np.isfinite(x).all():
        raise ValueError("decoded audio is empty or not finite")
    return hashlib.sha256(audio_io.to_pcm(x).tobytes()).hexdigest(), c6.excerpt(x)


def audit_audio(rows, roots):
    """File checks. Audio is hashed and decoded here, but never given to a model."""
    load_c6()
    flags, seen_path, seen_pcm = [], {}, {}
    for r in rows:
        path = audio_path(roots[r["role"]], r)
        if path is None:
            flag(flags, "path_outside_root", r["role"], [r], r["path"])
            continue
        seen_path.setdefault(os.path.normcase(path), []).append(r)
        if any(path.is_relative_to(s.resolve()) for s in SEALED):
            flag(flags, "sealed_path", r["role"], [r], "file is in a sealed project folder and was not opened")
        elif not path.is_file():
            flag(flags, "missing_file", r["role"], [r], r["path"])
        elif sha(path) != r["sha256"]:
            flag(flags, "file_hash_mismatch", r["role"], [r], r["path"])
        else:
            try:
                pcm, excerpt = load_excerpt(path, r["sha256"])
            except Exception as e:                          # undecodable audio is a data problem: flag it and go on
                flag(flags, "audio_unreadable", r["role"], [r], f"{type(e).__name__}: {e}")
                continue
            seen_pcm.setdefault(pcm, []).append(r)
            if excerpt is None:
                flag(flags, "audio_ineligible", r["role"], [r],
                     "needs 2.1 s of audio and a peak of at least 1e-4 in the first 5 s")
    for code, seen in (("duplicate_path", seen_path), ("duplicate_decoded_audio", seen_pcm)):
        for v, same in seen.items():
            if len(same) > 1:
                flag(flags, code, roles(same), same, v)
    return flags


def stop_if_flagged(flags, what):
    if flags:
        raise Refused(f"{what}: {len(flags)} flag(s), so nothing was scored by this command", flags)


# ------------------------------------------------------------------ lock
def make_lock(a):
    out = pathlib.Path(a.out).resolve()
    if out.exists():
        raise Refused(f"lock already exists: {out}")
    pre = fingerprint()
    cand = validate_candidate(read_pinned(a.candidate, a.candidate_sha256, "candidate"), pre)
    validate_reference(pre)
    spec, rows = {}, []
    for role in ("cry", "noncry"):
        path, want, root = (getattr(a, f"{role}_{k}") for k in ("manifest", "sha256", "root"))
        if not pathlib.Path(root).is_dir():
            raise Refused(f"{role} audio root not found: {root}")
        part = read_manifest(read_pinned(path, want, f"{role} manifest"), role)
        rows += part
        spec[role] = {"path": str(pathlib.Path(path).resolve()), "sha256": want,
                      "root": str(pathlib.Path(root).resolve()), "groups": len({key(r["group"]) for r in part})}
    stop_if_flagged(audit_rows(rows), "manifests")
    lock = {"schema": "bca182-eval-lock-1", "created_utc": utc(), "runner_sha256": sha(__file__),
            "candidate": {"path": str(pathlib.Path(a.candidate).resolve()), "sha256": a.candidate_sha256,
                          "name": cand["name"], "rule": cand["rule"], "threshold": cand["threshold"]},
            "reference": REFERENCE | {"sha256": pre["components"]["ml/models/model.json"]},
            "preprocessing": {"version": pre["version"], "sha256": pre["sha256"]}, "runtime": runtime(),
            "project_splits_sha256": sha(PROJECT_SPLITS), "gates": GATES, "manifests": spec}
    write_new(out, lock)
    print(json.dumps({"lock": str(out), "lock_sha256": sha(out), "cry_groups": spec["cry"]["groups"],
                      "noncry_groups": spec["noncry"]["groups"]}, indent=1))


def verify_fixed(lock):
    """Everything that decides a score. Called before scoring and again before results are written."""
    pre = fingerprint()
    current = {"runner_sha256": sha(__file__), "gates": GATES, "runtime": runtime(),
               "preprocessing": {"version": pre["version"], "sha256": pre["sha256"]},
               "project_splits_sha256": sha(PROJECT_SPLITS),
               "reference": REFERENCE | {"sha256": pre["components"]["ml/models/model.json"]}}
    changed = [k for k, v in current.items() if lock.get(k) != v]
    if changed:
        raise Refused(f"changed since the lock was made: {', '.join(changed)}")
    c = lock["candidate"]
    cand = validate_candidate(read_pinned(c["path"], c["sha256"], "candidate"), pre)
    if any(cand[k] != c[k] for k in ("name", "rule", "threshold")):
        raise Refused("the locked candidate name, rule or threshold does not match the candidate file")
    rows = []
    for role in ("cry", "noncry"):
        m = lock["manifests"][role]
        part = read_manifest(read_pinned(m["path"], m["sha256"], f"{role} manifest"), role)
        if len({key(r["group"]) for r in part}) != m["groups"]:
            raise Refused(f"locked {role} group count does not match its manifest")
        rows += part
    return cand, rows, validate_reference(pre)


def open_lock(path, expected):
    lock = parse_json(read_pinned(path, expected, "lock"), "lock")
    if not isinstance(lock, dict) or lock.get("schema") != "bca182-eval-lock-1":
        raise Refused("unknown lock schema")
    try:
        cand, rows, reference = verify_fixed(lock)
    except (KeyError, TypeError) as e:
        raise Refused(f"lock is incomplete: {e}") from None
    return lock, cand, rows, reference


def row_ids(r):
    out = [["group", key(r["group"])], ["clip", key(r["clip_id"])], ["file", r["sha256"]],
           ["source item", key(r["source"]) + "|" + key(r["source_id"])]]
    return out + ([["infant", key(r["infant_id"])]] if r["infant_id"] else [])


def used_flags(rows, lock_sha):
    """Groups, infants, clips, source items and files that were, or may have been, scored under another lock."""
    flags = []
    for p in sorted((BASE / "used").glob("*.json")):
        if p.stem == lock_sha:
            continue
        entry = parse_json(p.read_bytes(), f"ledger entry {p.name}")
        if not isinstance(entry, dict) or not isinstance(entry.get("ids"), list):
            raise Refused(f"ledger entry {p.name} is incomplete")
        old = {tuple(v) for v in entry["ids"]}
        for r in rows:
            hit = [kind for kind, v in row_ids(r) if (kind, v) in old]
            if hit:
                flag(flags, "already_evaluated", r["role"], [r], f"{', '.join(hit)} used by lock {p.stem[:12]}")
    return flags


def run_dir(lock_sha):
    return BASE / "runs" / lock_sha[:16]


def checked(lock_path, lock_sha):
    lock, cand, rows, reference = open_lock(lock_path, lock_sha)
    flags = audit_rows(rows) + used_flags(rows, lock_sha)
    if not flags:                                           # audio is opened only after every metadata check passes
        flags = audit_audio(rows, {r: lock["manifests"][r]["root"] for r in ("cry", "noncry")})
    stop_if_flagged(flags, "evaluation inputs")
    return lock, cand, rows, reference


# ------------------------------------------------------------------ scoring
class Backend:
    """Real preprocessing and models. Receives an excerpt and its clip ID, never the label."""

    def __init__(self, cand, reference):
        self.c6 = c6 = load_c6()
        import ai_edge_litert
        from ai_edge_litert.interpreter import Interpreter
        if pathlib.Path(ai_edge_litert.__file__).resolve().parent != (c6.RT / "ai_edge_litert").resolve():
            raise Refused("LiteRT was imported from an unexpected folder")
        from audio_io import to_pcm
        from featlib import Extractor
        from sim import render
        from test_model_parity_helper import prob
        self.to_pcm, self.render, self.prob = to_pcm, render, prob
        self.cand, self.reference = cand, reference
        self.model = c6.bm.Pretrained(c6.BD / "models" / "google.tflite", Interpreter)
        self.classes = {}
        for name in cand["inputs"]:
            if name.startswith(("yamnet_logit:", "yamnet_score:")):
                label = name.split(":", 1)[1]
                if self.model.classes.count(label) != 1:
                    raise Refused(f"unknown YAMNet class: {label}")
                self.classes[name] = self.model.classes.index(label)
        self.ext = Extractor()

    def close(self):
        self.ext.close()

    def yamnet(self, samples):
        out = []
        for start in self.c6.STARTS:
            w = samples[start:start + self.c6.SPAN_Y]
            self.model.model.set_tensor(self.model.input["index"], (w * self.c6.window_gain(w)).astype(np.float32))
            self.model.model.invoke()
            out.append(self.model.model.get_tensor(self.model.output["index"])[0].copy())
        return np.stack(out)

    def condition(self, excerpt, clip_id, cond):
        levels = self.c6.bm.CONDITIONS[cond]
        if levels is None:
            return self.to_pcm(excerpt)
        seed = int(hashlib.sha256(clip_id.encode()).hexdigest()[:8], 16)
        return self.to_pcm(self.render(excerpt, np.random.default_rng(seed), *levels, pad=False)[0])

    def score(self, excerpt, clip_id):
        c6, out = self.c6, {}
        for cond in CONDS:
            pcm = self.condition(excerpt, clip_id, cond)
            features = np.concatenate([self.ext(pcm[a:a + c6.SPAN_F]) for a in c6.STARTS])
            if features.shape != (3, 72):
                raise RuntimeError("unexpected feature window count")
            yam, parts = self.yamnet(pcm.astype(np.float32) / 32768), []
            for name in self.cand["inputs"]:
                if name == "bmfeat1":
                    parts.append(features.astype(float))
                elif name == "frozen_logit":
                    parts.append(c6.logit(self.prob(self.reference, features), SPEC["frozen_logit_eps"])[:, None])
                else:
                    feature = yam[:, self.classes[name]]
                    if name.startswith("yamnet_logit:"):
                        feature = c6.logit(feature, SPEC["yamnet_logit_eps"])
                    parts.append(feature[:, None])
            inputs = np.concatenate(parts, axis=1)
            if self.cand.get("kind") == "window_small_tree":
                p = numeric_tree_prob(self.cand["trees"], self.cand["intercept"], inputs)
            else:
                p = c6.combo_prob(self.cand, inputs)
            out[cond] = {"candidate": float(np.max(p) if self.cand["rule"] == "max" else np.median(p)),
                         REF: float(c6.bm.window_score(self.prob(self.reference, self.ext(pcm))))}
        return out


def valid_scores(s):
    return (isinstance(s, dict) and set(s) == set(CONDS)
            and all(isinstance(s[c], dict) and set(s[c]) == {"candidate", REF}
                    and all(number(v) and 0 <= v <= 1 for v in s[c].values()) for c in CONDS))


def self_test(backend):
    """Synthetic tone plus noise, scored twice before any evaluation clip. Values are not shown."""
    t = np.arange(SPEC["excerpt_samples"]) / SPEC["sample_rate"]
    x = (0.2 * np.sin(2 * np.pi * 440 * t) + np.random.default_rng(0).normal(0, 0.01, len(t))).astype(np.float32)
    first = backend.score(x, "synthetic-self-test")
    if not valid_scores(first) or backend.score(x, "synthetic-self-test") != first:
        raise Refused("the synthetic self-test failed or was not repeatable; this command scored no evaluation clip")


def load_checkpoint(path, rows, lock_sha):
    """Scores already saved under this lock. An unfinished last line from an interruption is dropped."""
    if not path.exists():
        return {}
    data = path.read_bytes()
    if data and not data.endswith(b"\n"):
        data = data[:data.rfind(b"\n") + 1]
        with open(path, "r+b") as f:
            f.truncate(len(data))
    want, done = {r["clip_id"]: r for r in rows}, {}
    for line in data.splitlines():
        s = parse_json(line, "checkpoint row")
        r = want.get(s.get("clip_id")) if isinstance(s, dict) else None
        if (r is None or s.get("lock") != lock_sha or s.get("sha256") != r["sha256"] or s.get("group") != r["group"]
                or r["clip_id"] in done or not valid_scores(s.get("scores"))):
            raise Refused("checkpoint does not match the locked manifests")
        done[r["clip_id"]] = s["scores"]
    return done


def summarize(rows, scores, thresholds):
    """Counts are per source group. Duplicate groups are refused, not merged."""
    if len({key(r["group"]) for r in rows}) != len(rows):
        raise Refused("duplicate source group in the results")
    cry = np.array([r["role"] == "cry" for r in rows])
    n, m = int(cry.sum()), int((~cry).sum())
    if not n or not m:
        raise Refused("both cry and non-cry source groups are required")
    arms, alerts = {}, {}
    for arm, threshold in thresholds.items():
        conds, alerts[arm] = {}, {}
        for cond in CONDS:
            a = np.array([scores[r["clip_id"]][cond][arm] >= threshold for r in rows])
            alerts[arm][cond] = a
            tp, fp, lim = int(a[cry].sum()), int(a[~cry].sum()), limits(cond, n, m)
            rec, fa, cats = wilson(tp, n), wilson(fp, m), {}
            for r, hit in zip(rows, a):
                if hit and r["role"] == "noncry":
                    cats[r["category"]] = cats.get(r["category"], 0) + 1
            conds[cond] = {
                "cry_groups": n, "detected_groups": tp, "recall": tp / n, "recall_wilson95": rec,
                "noncry_groups": m, "false_alert_groups": fp, "false_alert_rate": fp / m, "false_alert_wilson95": fa,
                "false_alert_categories": dict(sorted(cats.items())), **lim,
                "gates": {"recall": tp >= lim["min_detected"], "false_alerts": fp <= lim["max_false_alerts"]},
                "whole_interval_within_limit": {"recall": rec[0] >= float(GATES[cond]["recall_min"]),
                                                "false_alerts": fa[1] <= float(GATES[cond]["false_alert_max"])}}
        arms[arm] = {"threshold": threshold, "conditions": conds,
                     "passes_all_gates": all(v for c in conds.values() for v in c["gates"].values())}
    x, y = alerts["candidate"], alerts[REF]
    paired = {f"{c}_{what}": {"only_candidate": int((x[c] & ~y[c] & mask).sum()),
                              "only_reference": int((~x[c] & y[c] & mask).sum())}
              for c in CONDS for what, mask in (("cries", cry), ("false_alerts", ~cry))}
    per_group = [{"group": r["group"], "clip_id": r["clip_id"], "label": r["role"], "category": r["category"],
                  "scores": scores[r["clip_id"]],
                  "alerts": {a: {c: bool(alerts[a][c][i]) for c in CONDS} for a in alerts}} for i, r in enumerate(rows)]
    return {"unit": "source group (one excerpt each)", "arms": arms, "paired": paired, "groups": per_group}


def run(lock_path, lock_sha, backend_factory=Backend):
    with only_run():
        out = run_dir(lock_sha)
        if (out / "results.json").exists():
            raise Refused(f"results already exist: {out / 'results.json'}")
        lock, cand, rows, reference = checked(lock_path, lock_sha)
        ids = [v for r in rows for v in row_ids(r)]
        marker, scores_file = BASE / "used" / f"{lock_sha}.json", out / "scores.jsonl"
        if marker.exists():
            entry = parse_json(marker.read_bytes(), "used-data record")
            if not isinstance(entry, dict) or entry.get("lock_sha256") != lock_sha or entry.get("ids") != ids:
                raise Refused("used-data record does not match the locked manifests")
        elif scores_file.exists():
            raise Refused("saved scores exist without a used-data record")
        done = load_checkpoint(scores_file, rows, lock_sha)
        roots = {r: lock["manifests"][r]["root"] for r in ("cry", "noncry")}
        backend = backend_factory(cand, reference)
        try:
            self_test(backend)
            if not marker.exists():
                write_new(marker, {"lock_sha256": lock_sha, "started_utc": utc(), "ids": ids})   # used from here on
            out.mkdir(parents=True, exist_ok=True)
            with open(scores_file, "a", encoding="utf-8", newline="\n") as f:
                for r in rows:
                    if r["clip_id"] in done:
                        continue
                    path = audio_path(roots[r["role"]], r)
                    try:
                        excerpt = load_excerpt(path, r["sha256"])[1] if path else None
                    except Exception as e:
                        raise Refused(f"could not read {r['clip_id']} again: {type(e).__name__}: {e}") from None
                    if excerpt is None:
                        raise Refused(f"audio moved or became ineligible after the checks: {r['clip_id']}")
                    s = backend.score(excerpt, r["clip_id"])
                    if not valid_scores(s):
                        raise Refused(f"invalid score for {r['clip_id']}")
                    f.write(json.dumps({"lock": lock_sha, "clip_id": r["clip_id"], "group": r["group"],
                                        "sha256": r["sha256"], "scores": s}) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
                    done[r["clip_id"]] = s
        finally:
            backend.close()
        if load_checkpoint(scores_file, rows, lock_sha) != done:
            raise Refused("saved scores do not match the scores from this run")
        read_pinned(lock_path, lock_sha, "lock")
        verify_fixed(lock)                                  # nothing is published if a pinned input changed
        result = {"schema": "bca182-eval-results-1", "finished_utc": utc(), "lock_sha256": lock_sha,
                  "scores_sha256": sha(scores_file), "candidate": lock["candidate"], "reference": lock["reference"],
                  "preprocessing": lock["preprocessing"], "manifests": lock["manifests"], "gates": GATES,
                  **summarize(rows, done, {"candidate": cand["threshold"], REF: REFERENCE["threshold"]})}
        result["candidate_passes"] = result["arms"]["candidate"]["passes_all_gates"]
        result["note"] = ("Laptop evaluation with simulated quiet audio. The deployed reference is for comparison only. "
                          "Passing the gates does not prove the true rates or the board's performance. Do not tune on "
                          "these groups.")
        write_new(out / "results.json", result)
        show(result)
        print(f"results: {out / 'results.json'}")
        return result


def show(result):
    word = lambda ok: "PASS" if ok else "FAIL"  # noqa: E731
    for arm, t in result["arms"].items():
        print(f"{arm} (threshold {t['threshold']}): {word(t['passes_all_gates'])}")
        for cond, v in t["conditions"].items():
            r, f = v["recall_wilson95"], v["false_alert_wilson95"]
            print(f"  {cond}: cries {v['detected_groups']}/{v['cry_groups']} (need {v['min_detected']}, "
                  f"95% {r[0]:.4f}-{r[1]:.4f}) {word(v['gates']['recall'])}; "
                  f"false alerts {v['false_alert_groups']}/{v['noncry_groups']} (max {v['max_false_alerts']}, "
                  f"95% {f[0]:.4f}-{f[1]:.4f}) {word(v['gates']['false_alerts'])}")
    print("CANDIDATE", word(result["candidate_passes"]))


def check(lock_path, lock_sha):
    _, _, rows, _ = checked(lock_path, lock_sha)
    print(json.dumps({"status": "ready", "cry_groups": sum(r["role"] == "cry" for r in rows),
                      "noncry_groups": sum(r["role"] == "noncry" for r in rows), "flags": []}, indent=1))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("fingerprint")
    p = sub.add_parser("lock")
    for name in ("candidate", "candidate-sha256", "cry-manifest", "cry-sha256", "cry-root", "noncry-manifest",
                 "noncry-sha256", "noncry-root", "out"):
        p.add_argument("--" + name, required=True)
    for name in ("check", "run"):
        p = sub.add_parser(name)
        p.add_argument("--lock", required=True)
        p.add_argument("--lock-sha256", required=True)
    a = ap.parse_args(argv)
    try:
        if a.command == "fingerprint":
            print(json.dumps(fingerprint(), indent=1))
        elif a.command == "lock":
            make_lock(a)
        else:
            {"check": check, "run": run}[a.command](a.lock, a.lock_sha256)
    except Refused as e:
        print(json.dumps({"status": "refused", "reason": str(e), "flags": e.flags}, indent=1))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
