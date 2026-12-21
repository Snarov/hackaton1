"""Detect dominant ruled tables, read individual lines, keep page coordinates."""
from dataclasses import dataclass, field
from itertools import pairwise

import cv2
import numpy as np

from grid import axes, lines, runs


@dataclass
class Cell:
    box: tuple
    crops: list = field(default_factory=list, repr=False)
    readings: list = field(default_factory=list)

    @property
    def text(self):
        return " ".join(t for t, _ in self.readings).strip()

    @property
    def confidence(self):
        return min((c for _, c in self.readings), default=0.)

    def audit(self):
        return dict(box=self.box, lines=self.readings)


def table_axes(gray):
    v, h = lines(gray)
    cols, rows = axes(v, .43), axes(h.T, .43)
    turns = int(len(cols) > len(rows))
    if turns:
        gray = np.ascontiguousarray(np.rot90(gray))
        v, h = lines(gray)
        cols, rows = axes(v, .43), axes(h.T, .43)
    if len(rows) < 7 or len(cols) < 4:
        return
    ys = [y for y, *_ in rows]
    pitch = np.median(np.diff(ys))
    regular = np.flatnonzero(abs(np.diff(ys) - pitch) < pitch * .25)
    if len(regular) < max(5, len(ys) * .5):
        return
    left, right = np.median([rows[i][1:3] for i in regular], axis=0)
    xs = [x for x, *_ in cols if left - 25 <= x <= right + 25]
    if len(xs) < 4 or max(np.diff(xs)) < .18 * (right - left):
        return
    # In the target form family the description is the widest column, near the left.
    if np.argmax(np.diff(xs)) > (len(xs) - 2) / 2:
        turns += 2
        gray = np.ascontiguousarray(np.rot90(gray, 2))
        v, h = np.rot90(v, 2), np.rot90(h, 2)
        xs = [gray.shape[1] - 1 - x for x in reversed(xs)]
        ys = [gray.shape[0] - 1 - y for y in reversed(ys)]
        regular = [len(ys) - 2 - int(i) for i in reversed(regular)]
    first = max(0, int(regular[0]) - 1)
    if first and ys[first+1] - ys[first] < pitch * 1.5 and ys[first] - ys[first-1] < pitch * 2:
        first -= 1
    last = int(regular[-1]) + 1
    return gray, v, h, xs, ys[first:last+1], turns


def refine(mask, x, a, b):
    """Find a local grid edge to accommodate curvature and shear."""
    start = max(x - 22, 0)
    block = mask[a:b, start:x+23]
    if not block.size:
        return x
    density = (block > 0).mean(axis=0)
    support = np.flatnonzero(density >= max(.18, density.max() * .5))
    if not len(support):
        return x
    return start + int(np.median(support))


def make_crops(image):
    if min(image.shape, default=0) < 4:
        return []
    mask = (image < 170).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    keep = np.zeros(count, dtype=bool)
    for i, (x, y, w, h, area) in enumerate(stats[1:].tolist(), 1):
        if area < 4 or (w > image.shape[1] * .6 and h < 5):
            continue
        if h > 2*w and (x < 2 or x+w >= image.shape[1]-1) and w < 5:
            continue
        keep[i] = True
    ink = keep[labels]
    crops = []
    for y, z in runs(ink.any(axis=1), gap=4):
        if z-y < 7 or ink[y:z].sum() < 20:
            continue
        xx = np.flatnonzero(ink[y:z].any(axis=0))
        # Include antialiasing and punctuation, suppress distant isolated specks.
        l, r = max(int(xx[0])-1, 0), int(xx[-1])+2
        crop = image[max(0,y-1):z+1, l:r]
        pad = max(3, round(crop.shape[0]*.16))
        crops.append(cv2.copyMakeBorder(crop, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255))
    return crops


def read_table(gray, rec):
    detected = table_axes(gray)
    if detected is None:
        return None
    im, v, h, xs, ys, turns = detected
    rows = []
    for a, b in pairwise(ys):
        row = []
        for left, right in pairwise(xs):
            x1, x2 = [refine(v, x, a+4, b-4) for x in (left, right)]
            y1, y2 = [refine(h.T, y, x1+4, x2-4) for y in (a, b)]
            region = im[y1+3:y2-3, x1+3:x2-3].copy()
            # Only erase border fragments near a detected boundary.
            for m, mask in ((region, h), (region.T, v.T)):
                fragments = (mask[y1+3:y2-3, x1+3:x2-3] if mask is h
                             else mask[x1+3:x2-3, y1+3:y2-3])
                for side in (slice(0, 14), slice(-14, None)):
                    m[side][fragments[side] > 0] = 255
                for part in (m[:14], m[-14:]):
                    if part.size:
                        part[(part < 170).mean(axis=1) > .60] = 255
            row.append(Cell((x1, y1, x2, y2), make_crops(region)))
        rows.append(row)
    cells = [c for row in rows for c in row]
    results = iter(rec([img for c in cells for img in c.crops]))
    for c in cells:
        c.readings = [next(results) for _ in c.crops]
    return rows, turns
