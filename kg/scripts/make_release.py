"""Build the public release promised by the Data Availability statement of paper 2 in release/vsd-graphrag/ (a git
repository of its own, ready to push) and release/vsd-graphrag.zip (the same files, for a web upload).

Included: the curated core dataset (data_vsd_kakao/), the enrichment (kg/enrichment/), the Cypher scripts
(kg/neo4j/), all results (kg/out/), all scripts (kg/scripts/, kg/requirements.txt, kg/README.md, kg/REPORT.md), and
kg/release/{README.md, LICENSE, LICENSE-DATA.md} at the top. Left out: the manuscripts (kg/paper/, under review), the
Aura chat app (graphrag/), caches, local settings and credentials (none of which live in the project). Absolute paths
of this computer in logs are replaced by <project> or <home>; the build stops if any trace of the local user name or a
credential setting is left.

The text passages included are the curators' own Indonesian paraphrases (see data_vsd_kakao/CATATAN_DATASET.md), so
no copyrighted source text is redistributed.
Usage: .venv/Scripts/python kg/scripts/make_release.py
"""
from __future__ import annotations

import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "release" / "vsd-graphrag"
ZIP = ROOT / "release" / "vsd-graphrag.zip"
INCLUDE = ["data_vsd_kakao", "kg/enrichment", "kg/neo4j", "kg/out", "kg/scripts", "kg/README.md", "kg/REPORT.md",
           "kg/requirements.txt", "kg/.gitignore"]
TOP = ["README.md", "LICENSE", "LICENSE-DATA.md", ".gitignore"]          # from kg/release/
SKIP_DIRS = {"__pycache__"}
SKIP_FILES = {"index.npz"}                               # embedding cache, rebuilt on demand
SKIP_SUFFIXES = {".pt"}                                  # trained model weights, not versioned (kg/.gitignore)
TEXT = {".txt", ".sh", ".md", ".json", ".jsonl", ".py", ".cypher", ".tsv", ".html", ".ttl", ".tex", ".mjs", ".csv"}
FORBIDDEN = [re.compile(p) for p in (r"NEO4J_PASSWORD\s*=\s*[^.\s<]", r"GEMINI_API_KEY\s*=\s*[^.\s<]",
                                     r"neo4j\+s://[0-9a-f]{8}\.")]


def path_variants(p: Path):
    s = str(p)
    yield s.replace("\\", "\\\\")                       # as escaped inside JSON
    yield s
    yield p.as_posix()
    if re.match(r"^[A-Za-z]:", s):
        yield "/" + s[0].lower() + p.as_posix()[2:]      # MSYS / Git Bash form, /c/Users/...


def clean_out():
    if OUT.exists():                                     # keep the release's own .git so it can be re-committed
        for child in OUT.iterdir():
            if child.name != ".git":
                shutil.rmtree(child) if child.is_dir() else child.unlink()
    OUT.mkdir(parents=True, exist_ok=True)


def copy_tree():
    n = 0
    for item in INCLUDE:
        src = ROOT / item
        files = [src] if src.is_file() else [f for f in src.rglob("*") if f.is_file()]
        for f in files:
            if SKIP_DIRS & set(f.relative_to(ROOT).parts) or f.name in SKIP_FILES or f.suffix in SKIP_SUFFIXES:
                continue
            dst = OUT / f.relative_to(ROOT)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dst)
            n += 1
    for name in TOP:
        shutil.copy2(ROOT / "kg" / "release" / name, OUT / name)
        n += 1
    return n


def scrub():
    """Replace this computer's paths; drop the manuscript step of run_all.sh (kg/paper is not released)."""
    subs = [(v, "<project>") for v in path_variants(ROOT)] + [(v, "<home>") for v in path_variants(Path.home())]
    changed = []
    for f in OUT.rglob("*"):
        if ".git" in f.relative_to(OUT).parts or not f.is_file() or f.suffix.lower() not in TEXT:
            continue
        t = f.read_text(encoding="utf8", errors="surrogateescape")
        new = t
        for old, rep in subs:
            new = new.replace(old, rep)
        if f.name == "run_all.sh":
            new = "".join(line for line in new.splitlines(keepends=True) if "kg/paper/" not in line)
        if new != t:
            f.write_text(new, encoding="utf8", errors="surrogateescape")
            changed.append(f.relative_to(OUT).as_posix())
    return changed


def check():
    user = Path.home().name.encode()
    bad = []
    for f in OUT.rglob("*"):
        if ".git" in f.relative_to(OUT).parts or not f.is_file():
            continue
        data = f.read_bytes()
        if user and user.lower() in data.lower():
            bad.append(f"{f.relative_to(OUT)}: local user name")
        if f.suffix.lower() in TEXT:
            text = data.decode("utf8", errors="ignore")
            bad += [f"{f.relative_to(OUT)}: {p.pattern}" for p in FORBIDDEN if p.search(text)]
    assert not bad, "left in the release:\n" + "\n".join(bad)


def make_zip():
    if ZIP.exists():
        ZIP.unlink()
    files = sorted(f for f in OUT.rglob("*") if f.is_file() and ".git" not in f.relative_to(OUT).parts)
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f"vsd-graphrag/{f.relative_to(OUT).as_posix()}")
    return len(files)


def main():
    clean_out()
    n = copy_tree()
    changed = scrub()
    check()
    nz = make_zip()
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file() and ".git" not in f.relative_to(OUT).parts)
    print(f"copied {n} files ({size / 1e6:.1f} MB) to {OUT.relative_to(ROOT)}; local paths replaced in: {changed}")
    print(f"wrote {ZIP.relative_to(ROOT)} ({nz} files, {ZIP.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
