"""Закрытый оценщик цикла autoresearch для второго задания. Агент его НЕ правит.

Запускает pipeline.py на каждом документе набора, сверяет вывод с эталоном
и печатает сводку. Главная метрика — score (больше — лучше).

Запуск: ~/.cache/tender-autoresearch/venv/bin/python evaluate.py > run.log 2>&1
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from rapidfuzz import fuzz

HOME = Path(os.environ.get("TENDER_AR_HOME", Path.home() / ".cache" / "tender-autoresearch"))
DATA = HOME / "data"
TESSDATA = HOME / "tessdata"
HERE = Path(__file__).resolve().parent
PIPELINE = HERE / "pipeline.py"
OUT = HERE / "out"

DEV_DOCS = ["vok", "ovos", "ovos_scan", "voel", "voel_scan"]  # набор для настройки (ovos — решение человека 19.12, voel — 20.12)
TIME_BUDGET = 300           # секунд на документ; дольше — провал
NAME_MIN_RATIO = 70         # порог похожести наименований

UNITS = {
    "км": "км", "км.": "км", "км.ленты": "км", "кмленты": "км",
    "км.каб": "км.каб", "кмкаб": "км.каб", "км.каб.": "км.каб",
    "км.тр": "км.тр", "кмтр": "км.тр", "км.тр.": "км.тр",
    "м": "м", "м.": "м", "п.м": "м", "пм": "м",
    "м2": "м2", "м²": "м2", "кв.м": "м2",
    "м3": "м3", "м³": "м3", "куб.м": "м3",
    "шт": "шт", "шт.": "шт",
    "кг": "кг", "кг.": "кг",
    "участок": "участок", "уч.": "участок",
    "стр.дл": "стр.дл", "стрдл": "стр.дл",
    "компл": "компл", "компл.": "компл", "к-т": "компл",
}

LOOKALIKE = str.maketrans("aceopxykmtbhABCEHKMOPTXY", "асеорхукмтвнАВСЕНКМОРТХУ")

FORBIDDEN_IN_PIPELINE = [
    r"\banthropic\b", r"\bopenai\b", r"\brequests\b", r"\burllib\b", r"http\.client",
    r"\bsocket\b", r"\bsubprocess\b", r"os\.system", r"\bclaude\b", r"etalon", r"эталон",
]


def norm_unit(u):
    u = str(u or "").strip().lower().replace(" ", "").translate(LOOKALIKE)
    return UNITS.get(u, u)


def norm_text(s):
    s = str(s or "").lower().replace("ё", "е").translate(LOOKALIKE)
    s = re.sub(r"[^\w\d]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_mark(s):
    return re.sub(r"\s+", "", str(s or "").lower().replace("ё", "е"))


def to_float(q):
    if isinstance(q, (int, float)):
        return float(q)
    try:
        return float(str(q).replace(",", ".").strip())
    except ValueError:
        return None


def qty_equal(a, b):
    return a is not None and b is not None and abs(a - b) <= 1e-6 + 1e-9 * abs(b)


def match(pred, gold, key_name="name"):
    """Сопоставление с наибольшим числом пар: одинаковые страница, единица и количество, похожее наименование.

    Жадное сопоставление теряет пары, когда одно наименование входит в другое
    («работа» и «работа + подпункт»): token_set_ratio даёт обоим 100, и жадный выбор
    может отдать строку не той позиции. Поэтому сначала пары берутся жадно по похожести
    (при равной token_set_ratio выше token_sort_ratio), затем увеличивающими путями
    (алгоритм Куна) число пар доводится до наибольшего.
    """
    edges = {i: [] for i in range(len(pred))}
    for i, p in enumerate(pred):
        pu, pq, pp = norm_unit(p.get("unit")), to_float(p.get("qty")), p.get("page")
        pn = norm_text(p.get(key_name))
        for j, g in enumerate(gold):
            if pp != g["page"] or pu != norm_unit(g["unit"]) or not qty_equal(pq, float(g["qty"])):
                continue
            gn = norm_text(g[key_name])
            r = fuzz.token_set_ratio(pn, gn)
            if r >= NAME_MIN_RATIO:
                edges[i].append(((r, fuzz.token_sort_ratio(pn, gn)), j))
    for i in edges:
        edges[i].sort(reverse=True)
    owner = {}  # gold j → pred i
    for w, i, j in sorted(((w, i, j) for i in edges for w, j in edges[i]), reverse=True):
        if j not in owner and i not in owner.values():
            owner[j] = i

    def augment(i, seen):
        for _, j in edges[i]:
            if j in seen:
                continue
            seen.add(j)
            if j not in owner or augment(owner[j], seen):
                owner[j] = i
                return True
        return False

    for i in edges:
        if i not in owner.values():
            augment(i, set())
    tp = sorted((i, j) for j, i in owner.items())
    used_p, used_g = {i for i, _ in tp}, {j for _, j in tp}
    prec = len(tp) / len(pred) if pred else 0.0
    rec = len(tp) / len(gold) if gold else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    if not pred and not gold:  # категории нет ни в эталоне, ни в ответе (ВОР без СО) — решение человека 21.12
        f1 = 1.0
    missed = [g for j, g in enumerate(gold) if j not in used_g]
    extra = [p for i, p in enumerate(pred) if i not in used_p]
    return {"tp": tp, "precision": prec, "recall": rec, "f1": f1, "missed": missed, "extra": extra}


def hardcode_gate(etalons):
    """Разборщик не должен содержать строк и чисел из эталонов и обращаться к сети или LLM."""
    src = PIPELINE.read_text(encoding="utf-8")
    for pat in FORBIDDEN_IN_PIPELINE:
        if re.search(pat, src, re.I):
            return f"запрещено в pipeline.py: {pat}"
    nsrc = norm_text(src)
    for et in etalons.values():
        for row in et["materials"] + et["works"] + et.get("needed", []):
            for field in ("name", "mark"):
                v = norm_text(row.get(field))
                if len(v) >= 12 and v in nsrc:
                    return f"строка из эталона в pipeline.py: «{row.get(field)}»"
        nums = set(re.findall(r"\d+[.,]\d+", src))
        for row in et["materials"] + et["works"]:
            q = float(row["qty"])
            if q != int(q):
                for s in (f"{q:g}", f"{q:g}".replace(".", ",")):
                    if s in nums:
                        return f"число из эталона в pipeline.py: {s}"
    return None


def run_pipeline(doc):
    OUT.mkdir(exist_ok=True)
    out = OUT / f"{doc}.json"
    if out.exists():
        out.unlink()
    env = dict(os.environ, TESSDATA_PREFIX=str(TESSDATA) + "/")
    t0 = time.time()
    try:
        proc = subprocess.run([sys.executable, str(PIPELINE), str(DATA / doc / "doc.pdf"), str(out)],
                              env=env, capture_output=True, text=True, timeout=TIME_BUDGET)
    except subprocess.TimeoutExpired:
        return None, time.time() - t0, "timeout"
    dt = time.time() - t0
    if proc.returncode != 0 or not out.exists():
        return None, dt, (proc.stderr or "")[-3000:]
    return json.loads(out.read_text(encoding="utf-8")), dt, None


def main():
    etalons = {d: json.loads((DATA / d / "etalon.json").read_text(encoding="utf-8")) for d in DEV_DOCS}
    gate = hardcode_gate(etalons)
    if gate:
        print("---\nscore:            0.000000\nstatus:           gate\ngate:            ", gate)
        return
    total_t, scores, lines, diag = 0.0, [], [], []
    for doc in DEV_DOCS:
        res, dt, err = run_pipeline(doc)
        total_t += dt
        if res is None:
            print(f"crash in {doc}:\n{err}")
            print("---\nscore:            0.000000\nstatus:           crash")
            return
        et = etalons[doc]
        m = match(res.get("materials", []), et["materials"])
        w = match(res.get("works", []), et["works"])
        marks = [fuzz.ratio(norm_mark(res["materials"][i].get("mark")), norm_mark(et["materials"][j]["mark"])) >= 85
                 for i, j in m["tp"]]
        mark_acc = sum(marks) / len(marks) if marks else 0.0
        doc_score = (m["f1"] + w["f1"]) / 2
        scores.append(doc_score)
        lines += [
            f"{doc}_score:        {doc_score:.6f}",
            f"{doc}_f1_materials: {m['f1']:.4f} (P {m['precision']:.3f} R {m['recall']:.3f}, {len(res.get('materials', []))} строк)",
            f"{doc}_f1_works:     {w['f1']:.4f} (P {w['precision']:.3f} R {w['recall']:.3f}, {len(res.get('works', []))} строк)",
            f"{doc}_mark_acc:     {mark_acc:.4f}",
            f"{doc}_seconds:      {dt:.1f}",
        ]
        for title, r in (("материалы", m), ("работы", w)):
            diag.append(f"== {doc} {title}: пропущено {len(r['missed'])}, лишних {len(r['extra'])}")
            diag += [f"  - пропущено: стр.{g['page']} | {g['name']} | {g['unit']} | {g['qty']}" for g in r["missed"]]
            diag += [f"  + лишнее:    стр.{p.get('page')} | {p.get('name')} | {p.get('unit')} | {p.get('qty')}" for p in r["extra"]]
    (HERE / "diag.txt").write_text("\n".join(diag) + "\n", encoding="utf-8")
    print("---")
    print(f"score:            {sum(scores) / len(scores):.6f}")
    print("status:           ok")
    print(f"total_seconds:    {total_t:.1f}")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
