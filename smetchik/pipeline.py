from __future__ import annotations

import csv
import json
import multiprocessing as mp
import os
import time
from dataclasses import replace
from pathlib import Path

import cv2

from .classify import classify_page, classification_scores
from .columns import column_map, expected_line_count
from .ocr import create_engine
from .orientation import choose_orientation
from .preprocess import deskew, neutralize_filled_regions
from .render import iter_render_pdf, page_count, render_page
from .rows import assemble_rows, group_visual_lines, parse_lines
from .tables import detect_horizontal_lines, detect_vertical_lines, estimate_table_bottom, select_layout
from .types import Token
from .units import ambiguous_meter_power


def _ordered_row(row: dict, page_type: str) -> dict:
    if page_type == "spec":
        return {
            "page": int(row["page"]),
            "pos": str(row.get("pos", "")),
            "name": str(row.get("name", "")),
            "mark": str(row.get("mark", "")),
            "unit": str(row.get("unit", "")),
            "qty": row.get("qty"),
        }
    return {
        "page": int(row["page"]),
        "name": str(row.get("name", "")),
        "unit": str(row.get("unit", "")),
        "qty": row.get("qty"),
    }


def _json_ready(rows: list[dict], page_type: str) -> list[dict]:
    return [_ordered_row(row, page_type) for row in rows]


def _write_debug_page(debug_dir: Path, page_number: int, image, layout, tokens, parsed_lines) -> None:
    debug_dir.mkdir(parents=True, exist_ok=True)
    canvas = image.copy()
    if layout is not None:
        for x in layout.lines:
            cv2.line(canvas, (int(x), 0), (int(x), canvas.shape[0] - 1), (255, 0, 0), 3)
    for token in tokens:
        cv2.rectangle(canvas, (int(token.x1), int(token.y1)), (int(token.x2), int(token.y2)), (0, 180, 0), 1)
    scale = 1400 / max(canvas.shape[:2])
    if scale < 1:
        canvas = cv2.resize(canvas, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(debug_dir / f"page_{page_number:02d}_cells.png"), canvas)
    with (debug_dir / f"page_{page_number:02d}_lines.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["y", "pos", "name", "mark", "unit_raw", "qty_raw", "units", "qtys", "row_start", "centered", "name_left_ratio"])
        for line in parsed_lines:
            writer.writerow([
                round(line.y, 1), line.pos, line.text, line.mark, line.unit_text, line.qty_text,
                "|".join(line.units), "|".join(str(x) for x in line.qtys), int(line.row_start), int(line.centered), round(line.name_left_ratio, 3),
            ])


def _detect_meter_power(image, token: Token, engine) -> str | None:
    """Recognize the tiny superscript of an ambiguous м²/м³ unit.

    Full-line OCR frequently collapses the superscript into ``$``, ``P`` or a
    Cyrillic lookalike.  The exponent itself is large enough when the upper
    right part of the tight unit box is magnified, so several adjacent windows
    are recognized and voted.  A leading vertical stroke of the letter м is
    often read as ``1`` and is ignored deliberately.
    """
    windows = [
        (0.62, 0.00, 1.00, 0.55),
        (0.65, 0.00, 1.00, 0.50),
        (0.70, 0.00, 1.00, 0.55),
        (0.55, 0.05, 0.98, 0.55),
    ]
    probes: list[Token] = []
    for xa, ya, xb, yb in windows:
        probes.append(Token(
            text="", score=0.0,
            x1=token.x1 + token.width * xa,
            y1=token.y1 + token.height * ya,
            x2=token.x1 + token.width * xb,
            y2=token.y1 + token.height * yb,
        ))
    recognized = engine.recognize_boxes(image, probes, padding=1)
    votes = {"2": 0.0, "3": 0.0}
    for text, score in recognized:
        for char in text:
            if char == "2":
                votes["2"] += max(float(score), 0.15)
            elif char in "3Зз":
                votes["3"] += max(float(score), 0.15)
            elif char in "вВ":
                # OCR's common confusion for a handwritten/italic superscript 3.
                votes["3"] += max(float(score), 0.15) * 0.35
    best = max(votes, key=votes.get)
    other = "3" if best == "2" else "2"
    if votes[best] >= 0.18 and votes[best] >= votes[other] * 1.15:
        return best
    return None


def _refine_meter_powers(image, tokens: list[Token], layout, unit_column: int, body_end: float, engine) -> list[Token]:
    refined: list[Token] = []
    for token in tokens:
        if (
            layout.column_index(token.cx) == unit_column
            and token.cy < body_end
            and ambiguous_meter_power(token.text)
        ):
            power = _detect_meter_power(image, token, engine)
            if power:
                refined.append(replace(token, text="м" + power, score=max(token.score, 0.9)))
                continue
        refined.append(token)
    return refined


def _process_page_image(original, page_number: int, engine, debug: Path | None) -> tuple[list[dict], list[dict], dict]:
    """Run the full single-page pipeline.  Pages are independent: table
    continuations are recognized from their own column headers, so no state
    needs to flow between pages and they can be processed in parallel."""
    page_started = time.perf_counter()
    clean = neutralize_filled_regions(original)
    del original
    oriented, quarter, orientation_scores = choose_orientation(clean, engine)
    if oriented is not clean:
        del clean
    upright, skew_angle = deskew(oriented)
    if upright is not oriented:
        del oriented
    # Cheap low-resolution probe first: title sheets and other non-table
    # pages score far below real table headers and skip the expensive
    # full-page OCR entirely.  The threshold sits well under the weakest
    # continuation-table score, so borderline pages still take the full
    # path and are decided by the high-resolution pass.
    probe_tokens = engine.classification_probe(upright)
    probe_spec, probe_vor = classification_scores(probe_tokens)
    if max(probe_spec, probe_vor) < 340.0:
        tokens = probe_tokens
        page_type, spec_score, vor_score = "other", probe_spec, probe_vor
    else:
        tokens = engine.ocr_page(upright)
        page_type, spec_score, vor_score = classify_page(tokens, None)
    layout = None
    parsed = []
    rows = []
    materials: list[dict] = []
    works: list[dict] = []
    if page_type in {"spec", "vor"}:
        vertical = detect_vertical_lines(upright)
        layout = select_layout(vertical, expected_line_count(page_type))
        if layout is not None:
            horizontal = detect_horizontal_lines(upright, layout.left, layout.right)
            body_end = estimate_table_bottom(horizontal, upright.shape[0])
            mapping = column_map(page_type)
            # Quantity cells benefit from a high-resolution second pass:
            # page-level OCR sometimes confuses narrow digits.  Unit cells
            # are deliberately not overwritten wholesale because the same
            # crop can destroy the tiny exponent in м²/м³; they get a
            # targeted superscript refinement below instead.
            numeric_tokens = [
                token for token in tokens
                if layout.column_index(token.cx) == mapping["qty"] and token.cy < body_end
            ]
            replacements = engine.recognize_boxes(upright, numeric_tokens, padding=2)
            replacement_by_key = {}
            for token, (text, score) in zip(numeric_tokens, replacements):
                if text.strip():
                    replacement_by_key[(round(token.x1, 1), round(token.y1, 1), round(token.x2, 1), round(token.y2, 1), token.text)] = (text, score)
            if replacement_by_key:
                enhanced = []
                for token in tokens:
                    key = (round(token.x1, 1), round(token.y1, 1), round(token.x2, 1), round(token.y2, 1), token.text)
                    if key in replacement_by_key:
                        text, score = replacement_by_key[key]
                        enhanced.append(replace(token, text=text, score=score))
                    else:
                        enhanced.append(token)
                tokens = enhanced
            tokens = _refine_meter_powers(upright, tokens, layout, mapping["unit"], body_end, engine)
            visual = group_visual_lines(tokens, layout, body_end, horizontal)
            parsed = parse_lines(visual, layout, page_type)
            rows = assemble_rows(parsed, page_type, page_number)
            if page_type == "spec":
                materials.extend(_json_ready(rows, "spec"))
            else:
                works.extend(_json_ready(rows, "vor"))
        else:
            page_type = "other"
    if debug:
        _write_debug_page(debug, page_number, upright, layout, tokens, parsed)
    info = {
        "page": page_number,
        "type": page_type,
        "quarter_turn": quarter,
        "orientation_scores": orientation_scores,
        "skew": skew_angle,
        "tokens": len(tokens),
        "rows": len(rows),
        "seconds": round(time.perf_counter() - page_started, 3),
        "spec_score": round(spec_score, 1),
        "vor_score": round(vor_score, 1),
    }
    return materials, works, info


_WORKER_ENGINE = None


def _worker_init(engine_name: str, project_root: str, threads: int) -> None:
    global _WORKER_ENGINE
    _WORKER_ENGINE = create_engine(engine_name, project_root, threads=threads)


def _worker_run(args) -> tuple[list[dict], list[dict], dict]:
    pdf_path, index, dpi, debug_dir = args
    image = render_page(pdf_path, index, dpi=dpi)
    debug = Path(debug_dir) if debug_dir else None
    return _process_page_image(image, index + 1, _WORKER_ENGINE, debug)


def process_pdf(pdf_path: str | Path, output_path: str | Path, engine_name: str = "rapid", debug_dir: str | Path | None = None, dpi: int = 300, workers: int = 2) -> dict:
    started = time.perf_counter()
    project_root = Path(__file__).resolve().parents[1]
    debug = Path(debug_dir) if debug_dir else None
    if debug:
        debug.mkdir(parents=True, exist_ok=True)

    total_pages = page_count(pdf_path)
    cores = os.cpu_count() or 4
    workers = max(1, min(int(workers), total_pages))
    # Spread available cores without oversubscribing them: each worker gets a
    # fair share, capped at 4 threads where ONNX scaling saturates anyway.
    worker_threads = max(1, min(4, cores // workers)) if workers > 1 else 4

    results: list[tuple[list[dict], list[dict], dict]]
    if workers <= 1:
        engine = create_engine(engine_name, project_root, threads=worker_threads)
        results = [
            _process_page_image(image, number, engine, debug)
            for number, image in enumerate(iter_render_pdf(pdf_path, dpi=dpi), 1)
        ]
    else:
        tasks = [(str(pdf_path), index, dpi, str(debug) if debug else None) for index in range(total_pages)]
        ctx = mp.get_context("spawn")
        with ctx.Pool(
            processes=workers,
            initializer=_worker_init,
            initargs=(engine_name, str(project_root), worker_threads),
        ) as pool:
            # imap preserves page order, so the assembled output is identical
            # to the sequential run regardless of completion order.
            results = list(pool.imap(_worker_run, tasks))

    materials: list[dict] = []
    works: list[dict] = []
    page_infos: list[dict] = []
    for page_materials, page_works, info in results:
        materials.extend(page_materials)
        works.extend(page_works)
        page_infos.append(info)

    answer = {"materials": materials, "works": works}
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(answer, ensure_ascii=False, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    if debug:
        (debug / "pages.json").write_text(json.dumps(page_infos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    elapsed = time.perf_counter() - started
    print(json.dumps({"seconds": round(elapsed, 3), "materials": len(materials), "works": len(works), "pages": page_infos}, ensure_ascii=False, indent=2))
    return answer
