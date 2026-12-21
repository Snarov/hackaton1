"""Offline, read-only checks of the solver. Writes only below out/hardcode-audit."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pypdfium2 as pdf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "hardcode-audit"
MODULES = ("solve", "grid", "tables", "ocr", "fields", "weights", "layout", "links")
sys.path.insert(0, str(ROOT))
from weights import verified_paths


def snapshot(directory):
    """Standalone runtime without tests, answer, scoring data or previously produced logs."""
    for module in MODULES:
        shutil.copyfile(ROOT / f"{module}.py", directory / f"{module}.py")
    shutil.copyfile(ROOT / "link_model.json", directory / "link_model.json")
    (directory / "models").mkdir()
    for key in ("small", "eslav"):
        for path in verified_paths(key):
            shutil.copyfile(path, directory / "models" / path.name)


def run(directory, name, source):
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        cwd = Path(tmp)
        snapshot(cwd)
        shutil.copyfile(source, cwd / name)
        subprocess.run([sys.executable, "-E", "-s", "-B", "solve.py", name, "--out", "trial"],
                       cwd=cwd, check=True, stdout=subprocess.DEVNULL)
        result = cwd / "trial"
        data = (result / "answer.json").read_bytes()
        log = [json.loads(line) for line in (result / "audit.jsonl").read_text(encoding="utf8").splitlines()]
        return data, log


def bag(answer, order=None):
    count = Counter()
    for kind, rows in answer.items():
        for item in rows:
            row = item.copy()
            if order is not None:
                row["page"] = order[row["page"]-1]
            count[kind, tuple(sorted(row.items()))] += 1
    return count


def check_real(source):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        folder = Path(tmp)
        first, log = run(folder, "renamed.pdf", source)
        expected = json.loads(first)
        ref = bag(expected)
        result = {"sha256": sha256(first).hexdigest(), "pages": len(log),
                  "rows": ref.total(), "published_byte_match": first == (ROOT / "answer.json").read_bytes()}
        # Reorder original PDF objects, preserving scanned pixels.
        order = list(range(len(log), 0, -1))
        changed = folder / "reversed.pdf"
        with pdf.PdfDocument(source) as doc, pdf.PdfDocument.new() as new:
            new.import_pages(doc, pages=[n-1 for n in order])
            new.save(changed)
        second, _ = run(folder, "renamed.pdf", changed)
        restored = bag(json.loads(second), order)
        result["reversed"] = {"same_with_page_mapping": (ref & restored).total(),
                              "missing": (ref-restored).total(), "extra": (restored-ref).total()}
        # Reparse the same OCR readings, varying only the unit vocabulary.
        import fields
        from solve import assemble
        from layout import Schema
        from tables import Cell
        def replay(with_retries=True):
            rebuilt = {k: [] for k in expected}
            def restore(cells):
                return [Cell(c["box"], [True]*len(c["lines"]), c["lines"],
                             fill=c.get("fill",0.)) for c in cells]
            for page in log:
                for table in page.get("tables", [page]):
                    if not table.get("rows"):
                        continue
                    form = Schema(**table["columns"])
                    rows = [restore(header) for header in table["headers"]]
                    rows.extend(restore(r["cells"]) for r in table["rows"])
                    checks = {r["row"]: (r["second"]["unit"], r["second"]["qty"])
                              for r in table["rows"] if "second" in r}
                    retries = {r["row"]: r["raised_suffix_readings"] for r in table["rows"]
                               if "raised_suffix_readings" in r}
                    assemble(rows, page["page"], form, checks, rebuilt[form.kind], [],
                             retries if with_retries else None)
            return bag(rebuilt)
        result["replay_exact"] = replay() == ref
        if not result["replay_exact"]:
            raise RuntimeError("Replayed trace is not equivalent. Cannot isolate the vocabulary effect.")
        no_retry = replay(with_retries=False)
        result["without_power_retries"] = {"missing": (ref-no_retry).total(), "extra": (no_retry-ref).total()}
        saved = fields.UNITS
        try:
            result["ablation"] = {}
            for unit in ("стр.дл", "участок"):
                fields.UNITS = saved - {unit}
                trial = replay()
                result["ablation"][unit] = {"missing": (ref-trial).total(), "extra": (trial-ref).total()}
            fields.UNITS = saved - {"стр.дл", "участок"}
            trial = replay()
            result["ablation"]["both"] = {"missing": (ref-trial).total(), "extra": (trial-ref).total()}
        finally:
            fields.UNITS = saved
        return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", type=Path, help="Path to the supplied PDF, processed only on this machine")
    ap.add_argument("--font", default="arial.ttf")
    ap.add_argument("--other-font", default="times.ttf")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.pdf:
        report = check_real(args.pdf.resolve())
        (OUT / "real.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
        print(report, flush=True)
    from audit.probes import check_synthetic, check_parser
    report = {"synthetic": check_synthetic(run, OUT, args.font, args.other_font), "component": check_parser()}
    (OUT / "probes.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    tests = report["synthetic"]
    print("Synthetic pages matching exactly:", sum(v["exact"] for v in tests.values()), "/", len(tests))
    print("See", OUT / "probes.json")


if __name__ == "__main__":
    main()
