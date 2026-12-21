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
    native: bool = False
    verification: dict = field(default_factory=dict)
    fill: float = 0.

    @property
    def text(self):
        return " ".join(t for t, _ in self.readings).strip()

    @property
    def confidence(self):
        return min((c for _, c in self.readings), default=0.)

    def audit(self):
        info = dict(box=self.box, lines=self.readings)
        if self.native:
            info["source"] = "pdf"
        if self.verification:
            info["verification"] = self.verification
        if self.fill:
            info["fill"] = self.fill
        return info


def table_axes(gray, masks=None):
    v, h = lines(gray) if masks is None else masks
    cols, rows = axes(v, .43), axes(h.T, .43)
    if min(len(cols), len(rows)) < 4:
        return
    turns = int(len(cols) > len(rows))
    if turns:
        gray = np.ascontiguousarray(np.rot90(gray))
        v, h = np.rot90(h), np.rot90(v)
        cols, rows = rows, [(gray.shape[0]-1-x, a, b, n) for x,a,b,n in reversed(cols)]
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
    edges = ys[first:last+1]
    # On printed forms a multi-line heading can be several body rows tall.
    # Small internal dividers are not a reliable upper bound for that heading.
    boundary = h[max(0,edges[0]-3):edges[0]+4,xs[0]:xs[-1]]
    partial = boundary.any(axis=0).mean() < .78
    if first and (partial or edges[1]-edges[0] < pitch * 1.5):
        for top in reversed(ys[:first]):
            if edges[0]-top > pitch * 7:
                break
            rule = h[max(0, top-3):top+4, xs[0]:xs[-1]]
            if rule.any(axis=0).mean() >= .82:
                if partial:
                    edges[0] = top
                else:
                    edges.insert(0, top)
                break
    return gray, v, h, xs, edges, turns


def _bands(mask):
    """Spans crossed by at least four separate parallel rules."""
    starts = cv2.subtract(mask[:, 1:], mask[:, :-1])
    counts = cv2.reduce(starts, 1, cv2.REDUCE_SUM, dtype=cv2.CV_32S).ravel()
    for lo, hi in runs(counts >= 4*255, gap=max(8, len(mask)//100)):
        if hi - lo >= 60:
            yield lo, hi


def _local_grids(gray, v, h):
    # Compute support relative to a table, not the surrounding paper.
    for y0,y1 in _bands(v):
        top = max(0,y0-9)
        bottom = min(gray.shape[0],y1+9)
        for x0,x1 in _bands(h[top:bottom].T):
            if (x1-x0)*(y1-y0) < .018*gray.size:
                continue
            left, right = max(0,x0-9), min(gray.shape[1],x1+9)
            xm = v[top:bottom,left:right]
            ym = h[top:bottom,left:right]
            xs = [left+x for x,*_ in axes(xm,.48)]
            ys = [top+y for y,*_ in axes(ym.T,.48)]
            if len(xs)<4 or len(ys)<3 or min(np.diff(xs)) < 8 or min(np.diff(ys)) < 8:
                continue
            if any(len(axis) > 3 and max(np.diff(axis)) > .72*(axis[-1]-axis[0])
                   for axis in (xs,ys)):
                continue
            yield gray,v,h,xs,ys,0


def grids(gray):
    masks = lines(gray)
    main = table_axes(gray, masks)
    if main is not None:
        # Split stacked tables if the vertical rules stop between them.
        im,v,h,xs,ys,turns = main
        spans = list(_bands(v)) if any(np.diff(ys) > 1.6*np.median(np.diff(ys))) else []
        if len(spans) > 1:
            parts = list(_local_grids(im, v, h))
            if len(parts) > 1:
                for region in parts:
                    yield (*region[:-1], turns)
                return
        yield main
        return
    parts = list(_local_grids(gray, *masks))
    if not parts and np.std(gray[::8,::8]) > 2:
        # Recover interrupted or lightly printed lines only if the first pass failed.
        del masks
        parts = list(_local_grids(gray, *lines(gray, faint=True)))
    yield from parts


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
    # Split dense lines glued together by a border or a thin stray stroke.
    if image.shape[1] > image.shape[0] * 3:
        support = ink.sum(axis=1)
        threshold = support.max() * .035
        if threshold >= 3:
            gaps = support < threshold
            for a, b in runs(gaps):
                if b-a >= 5:
                    ink[a:b] = False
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


def line_fill(crops, width):
    """Width of the last printed line relative to its column."""
    if not crops or not width:
        return 0.
    ink = np.flatnonzero((crops[-1] < 170).any(axis=0))
    return round(min(1., (int(ink[-1]-ink[0])+1) / width), 4) if len(ink) else 0.


def clear_crossing_lines(region):
    """Keep central print when a margin stroke crosses both cell boundaries."""
    height, width = region.shape
    if height < 20 or width < height or width > 4*height:
        return
    if not np.any(region[0] < 170) or not np.any(region[-1] < 170):
        return
    n, labels, stats, _ = cv2.connectedComponentsWithStats((region < 170).astype(np.uint8))
    erase = np.zeros(n, dtype=bool)
    for i,(x, y, w, h, area) in enumerate(stats.tolist()[1:], 1):
        if h == height and w < .22 * width and (x+w <= .33*width or x >= .67*width):
            erase[i] = True
    if erase.any():
        region[erase[labels]] = 255


def _read_rows(detected, bounds, rec, lookup=None, fast=None, *, preview=False):
    im, v, h, xs, _, turns = detected
    rows = []
    for a, b in bounds:
        row = []
        for left, right in pairwise(xs):
            x1, x2 = [refine(v, x, a+4, b-4) for x in (left, right)]
            y1, y2 = [refine(h.T, y, x1+4, x2-4) for y in (a, b)]
            region = im[y1+3:y2-3, x1+3:x2-3].copy()
            clear_crossing_lines(region)
            # Only erase border fragments near a detected boundary.
            for m, mask in ((region, h), (region.T, v.T)):
                fragments = (mask[y1+3:y2-3, x1+3:x2-3] if mask is h
                             else mask[x1+3:x2-3, y1+3:y2-3])
                for side in (slice(0, 14), slice(-14, None)):
                    m[side][fragments[side] > 0] = 255
                for part in (m[:14], m[-14:]):
                    if part.size:
                        part[(part < 170).mean(axis=1) > .60] = 255
            cell = Cell((x1, y1, x2, y2), make_crops(region))
            cell.fill = line_fill(cell.crops, x2-x1)
            if lookup and cell.crops:
                text = lookup(cell.box, turns)
                if text:
                    cell.readings = [(text, 1.)]
                    cell.native = True
            row.append(cell)
        rows.append(row)
    cells = [c for row in rows for c in row if not c.native and c.crops]
    images = [img for c in cells for img in c.crops]
    if preview and (len(images) > 48 or sum(im.shape[1] / im.shape[0] for im in images) > 320):
        return []
    predictions = [None] * len(images)
    if fast and preview and len(images) > 18:
        predictions = fast(images)
    elif fast and not preview:
        wide = [i for i, img in enumerate(images) if img.shape[1] > 7*img.shape[0]]
        for i, (text, prob) in zip(wide, fast([images[i] for i in wide])):
            if prob >= .93 and len(text) >= 10:
                predictions[i] = (text, prob)
    pending = [i for i, value in enumerate(predictions) if value is None]
    for i, value in zip(pending, rec([images[i] for i in pending])):
        predictions[i] = value
    results = iter(predictions)
    for c in cells:
        c.readings = [next(results) for _ in c.crops]
    return rows


def _rotate(detected, k):
    im,v,h,xs,ys,turns = detected
    for _ in range(k):
        xs,ys = ys,[im.shape[1]-1-x for x in reversed(xs)]
        im,v,h = np.rot90(im),np.rot90(h),np.rot90(v)
    return im,v,h,xs,ys,(turns+k)%4


def read_tables(gray, rec, header_hint, continuation=None, lookup=None, fast=None):
    for grid in grids(gray):
        # A border strip with a few isolated rules is usually a drawing frame.
        if (grid[3][-1]-grid[3][0]) < .18*grid[0].shape[1] and max(np.diff(grid[4])) > .35*grid[0].shape[0]:
            continue
        for rotation in (0,2,1,3):
            candidate = _rotate(grid, rotation)
            _,_,_,xs,ys,turns = candidate
            if len(xs)<4 or len(xs)>32 or len(ys)<3:
                continue
            if np.median(np.diff(ys)) > 2.5*np.median(np.diff(xs)) and len(xs) > 10:
                continue
            bounds = list(pairwise(ys))
            if min(np.diff(xs)) < 9 or max(np.diff(ys[:3])) > .45*candidate[0].shape[0]:
                continue
            preview = _read_rows(candidate,bounds[:2],rec,lookup,fast,preview=True)
            if header_hint(preview) or (rotation == 0 and continuation and continuation(xs, preview)):
                rows = preview + _read_rows(candidate,bounds[2:],rec,lookup,fast)
                yield rows, turns
                break
