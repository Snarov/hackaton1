from __future__ import annotations

import csv
import json
import multiprocessing as mp
import os
import time
from dataclasses import replace
from pathlib import Path

import cv2

from .adaptive import adaptive_layout, detect_roles, infer_page_type, layout_signature, match_signature
from .classify import classify_page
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


def _extract_rows(upright, tokens, layout, page_type, engine, page_number, mapping=None):
    """Shared row extraction over a known column layout: second-pass numeric
    refinement, superscript units, visual grouping, parsing and assembly.
    With ``mapping=None`` the fixed roles of the reference form are used."""
    mapping = mapping or column_map(page_type)
    horizontal = detect_horizontal_lines(upright, layout.left, layout.right)
    body_end = estimate_table_bottom(horizontal, upright.shape[0])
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
    parsed = parse_lines(visual, layout, page_type, mapping=mapping)
    rows = assemble_rows(parsed, page_type, page_number)
    return rows, parsed


def _process_page_image(original, page_number: int, engine, debug: Path | None, memory: list | None = None) -> tuple[list[dict], list[dict], dict]:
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
    tokens = engine.ocr_page(upright)
    page_type, spec_score, vor_score = classify_page(tokens, None)
    layout = None
    parsed = []
    rows = []
    materials: list[dict] = []
    works: list[dict] = []
    vertical = detect_vertical_lines(upright)
    force_adaptive = os.environ.get("SMETCHIK_FORCE_ADAPTIVE") == "1"
    if page_type in {"spec", "vor"} and not force_adaptive:
        layout = select_layout(vertical, expected_line_count(page_type))
        if layout is not None:
            rows, parsed = _extract_rows(upright, tokens, layout, page_type, engine, page_number)
            if rows:
                if page_type == "spec":
                    materials.extend(_json_ready(rows, "spec"))
                else:
                    works.extend(_json_ready(rows, "vor"))
            else:
                layout = None

    # Adaptive rescue for unfamiliar forms.  The fixed-shape path above either
    # failed to find the exact reference layout or produced nothing; on pages
    # classified as non-tables the classification itself may have missed an
    # unknown header wording.  Roles are read from the header row, so any
    # ruled form with the same idea can still be parsed.
    rescue_sig: tuple[float, ...] = ()
    adaptive_info = None
    if not rows:
        rescue = adaptive_layout(vertical)
        if rescue is not None:
            rescue_sig = layout_signature(rescue)
            roles = None
            inherited = False
            if memory:
                for mem_sig, mem_type, mem_mapping in memory:
                    if match_signature(rescue_sig, mem_sig):
                        roles = dict(mem_mapping)
                        page_type = mem_type
                        inherited = True
                        break
            if roles is None:
                horizontal = detect_horizontal_lines(upright, rescue.left, rescue.right)
                body_end = estimate_table_bottom(horizontal, upright.shape[0])
                visual = group_visual_lines(tokens, rescue, body_end, horizontal)
                roles = detect_roles(visual, rescue)
                if roles is not None:
                    if page_type not in {"spec", "vor"}:
                        page_type = infer_page_type(roles)
                    elif "mark" in roles and page_type != "spec":
                        page_type = "spec"
            if roles is not None:
                mapping = dict(roles)
                rows, parsed = _extract_rows(upright, tokens, rescue, page_type, engine, page_number, mapping=mapping)
                if rows:
                    layout = rescue
                    adaptive_info = {"sig": list(rescue_sig), "mapping": mapping, "type": page_type}
                    if memory is not None and not inherited and not any(match_signature(rescue_sig, entry[0]) for entry in memory):
                        memory.append((rescue_sig, page_type, dict(mapping)))
                    if page_type == "spec":
                        materials.extend(_json_ready(rows, "spec"))
                    else:
                        works.extend(_json_ready(rows, "vor"))
    if page_type in {"spec", "vor"} and not rows:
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
    if rescue_sig:
        info["rescue_sig"] = list(rescue_sig)
    if adaptive_info:
        info["adaptive"] = adaptive_info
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

    # Document-memory pass.  Continuation pages carry no column headers, so
    # their column roles cannot be read from them directly; they inherit the
    # roles cracked on the form's first page whenever the ruling geometry
    # matches.  The pass runs sequentially in page order — deterministic and
    # limited to the few pages the parallel pass could not understand.
    memory: list = []
    for page_materials, page_works, info in results:
        adaptive_info = info.get("adaptive")
        if adaptive_info and (page_materials or page_works):
            sig = tuple(adaptive_info["sig"])
            if not any(match_signature(sig, entry[0]) for entry in memory):
                memory.append((sig, adaptive_info["type"], dict(adaptive_info["mapping"])))
    if memory:
        rescue_engine = create_engine(engine_name, project_root, threads=worker_threads)
        for index, (page_materials, page_works, info) in enumerate(results):
            if info["rows"] > 0:
                continue
            sig = tuple(info.get("rescue_sig") or ())
            if not sig or not any(match_signature(sig, entry[0]) for entry in memory):
                continue
            image = render_page(pdf_path, index, dpi=dpi)
            new_materials, new_works, new_info = _process_page_image(image, index + 1, rescue_engine, debug, memory=memory)
            if new_info["rows"] > 0:
                results[index] = (new_materials, new_works, new_info)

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
