"""Extract downloaded datasets safely and build ml/manifest/sources.csv.

Every clip gets: clip_id, source, path (relative to ml/data/raw), label (cry|noncry),
category, group (leakage group: recordings from the same original source file,
the same app install, or the same speaker share a group and never cross splits),
licence, attribution, url.

Archives are untrusted: members are extracted only if their resolved path stays
inside the target directory (zip) or via tarfile's 'data' filter (tar).

Usage: .venv\\Scripts\\python ml\\prepare_sources.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import pathlib
import re
import sys
import tarfile
import zipfile

ML = pathlib.Path(__file__).resolve().parent
RAW = ML / "data" / "raw"
MAN = ML / "manifest"


def sha256(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def safe_unzip(zp: pathlib.Path, dest: pathlib.Path, keep) -> int:
    n = 0
    dest = dest.resolve()
    with zipfile.ZipFile(zp) as z:
        for m in z.infolist():
            if m.is_dir() or not keep(m.filename):
                continue
            target = (dest / m.filename).resolve()
            if dest not in target.parents:
                raise RuntimeError(f"unsafe path in archive: {m.filename}")
            if target.exists() and target.stat().st_size == m.file_size:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(m) as src, open(target, "wb") as dst:
                dst.write(src.read())
            n += 1
    return n


def esc50(rows, archives):
    zp = RAW / "esc50" / "ESC-50-master.zip"
    archives["esc50"] = {"file": zp.name, "sha256": sha256(zp), "url": "https://github.com/karoldvl/ESC-50/archive/master.zip"}
    out = RAW / "esc50" / "x"
    safe_unzip(zp, out, lambda n: n.endswith((".wav", ".csv")) or n.endswith("LICENSE") or n.endswith("README.md"))
    base = out / "ESC-50-master"
    lic_text = (base / "LICENSE").read_text(encoding="utf-8", errors="replace")
    # LICENSE lists per-clip attributions: "<filename>  <freesound url> ... by <author>" (format varies)
    with open(base / "meta" / "esc50.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cry = r["category"] == "crying_baby"
            esc10 = r["esc10"] == "True"
            fs_id = r["src_file"]
            rows.append({
                "clip_id": f"esc50:{r['filename'][:-4]}", "source": "esc50",
                "path": str((base / "audio" / r["filename"]).relative_to(RAW)).replace("\\", "/"),
                "label": "cry" if cry else "noncry", "category": r["category"],
                "group": f"esc50:{fs_id}", "fold": r["fold"],
                "licence": "CC BY 3.0" if esc10 else "CC BY-NC 3.0",
                "attribution": f"ESC-50 (K. J. Piczak 2015); Freesound clip {fs_id}; per-clip credit in ESC-50 LICENSE",
                "url": f"https://freesound.org/s/{fs_id}/",
            })
    return lic_text


DAC_RE = re.compile(r"^(?P<uuid>[0-9A-Fa-f-]{36})-(?P<ts>\d+)-(?P<ver>[\d.]+)-(?P<g>[mf])-(?P<age>\d+)-(?P<reason>[a-z]+)\.wav$")


def donateacry(rows, archives):
    base = RAW / "donateacry" / "repo" / "donateacry_corpus_cleaned_and_updated_data"
    head = (RAW / "donateacry" / "repo" / ".git" / "HEAD")
    archives["donateacry"] = {"git": "https://github.com/gveres/donateacry-corpus", "head_file": head.read_text().strip() if head.exists() else ""}
    for p in sorted(base.rglob("*.wav")):
        m = DAC_RE.match(p.name)
        group = f"dac:{m.group('uuid').lower()}" if m else f"dac:file:{p.stem}"
        rows.append({
            "clip_id": f"dac:{p.stem}", "source": "donateacry",
            "path": str(p.relative_to(RAW)).replace("\\", "/"), "label": "cry", "category": f"infant_cry_{p.parent.name}",
            "group": group, "fold": "",
            "licence": "ODbL 1.0 (database) / DbCL 1.0 (contents)",
            "attribution": "donateacry-corpus, Donate-a-cry campaign (newparentsapps.com)",
            "url": "https://github.com/gveres/donateacry-corpus",
        })


def librispeech(rows, archives):
    tp = RAW / "minilibrispeech" / "dev-clean-2.tar.gz"
    archives["minilibrispeech"] = {"file": tp.name, "sha256": sha256(tp), "url": "https://www.openslr.org/resources/31/dev-clean-2.tar.gz"}
    out = RAW / "minilibrispeech" / "x"
    if not (out / "LibriSpeech").exists():
        out.mkdir(parents=True, exist_ok=True)
        with tarfile.open(tp) as t:
            t.extractall(out, filter="data")
    # Keep one ~utterance per chapter (enough speech variety, bounded size): first 6 utterances per speaker
    by_spk: dict[str, list[pathlib.Path]] = {}
    for p in sorted((out / "LibriSpeech" / "dev-clean-2").rglob("*.flac")):
        by_spk.setdefault(p.parts[-3], []).append(p)
    for spk, files in sorted(by_spk.items()):
        for p in files[:6]:
            rows.append({
                "clip_id": f"ls:{p.stem}", "source": "minilibrispeech",
                "path": str(p.relative_to(RAW)).replace("\\", "/"), "label": "noncry", "category": "speech",
                "group": f"ls:{spk}", "fold": "", "licence": "CC BY 4.0",
                "attribution": "Mini LibriSpeech dev-clean-2 (OpenSLR SLR31), derived from LibriSpeech (Panayotov et al. 2015) / LibriVox",
                "url": "https://www.openslr.org/31/",
            })


def main() -> int:
    rows, archives = [], {}
    esc50(rows, archives)
    donateacry(rows, archives)
    librispeech(rows, archives)
    # Optional user-supplied licensed clips (e.g. music confusers): ml/manifest/extra_*.csv with the
    # same columns; files under ml/data/raw/extra/. Every row must state licence, attribution, url.
    for extra in sorted(MAN.glob("extra_*.csv")):
        with open(extra, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if not (r.get("licence") and r.get("attribution") and r.get("group") and r.get("label") in ("cry", "noncry")):
                    raise SystemExit(f"{extra.name}: row {r.get('clip_id')} lacks licence/attribution/group/label")
                rows.append(r)
    MAN.mkdir(parents=True, exist_ok=True)
    cols = ["clip_id", "source", "path", "label", "category", "group", "fold", "licence", "attribution", "url"]
    with open(MAN / "sources.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    (MAN / "archives.json").write_text(json.dumps(archives, indent=2) + "\n", encoding="utf-8")
    from collections import Counter
    c = Counter((r["source"], r["label"]) for r in rows)
    print("clips:", len(rows), dict(c))
    print("groups:", len({r["group"] for r in rows}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
