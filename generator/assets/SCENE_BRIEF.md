# Brief: background scenes for synthetic photos

You draw background scenes as SVG for a generator of synthetic "photos" (fictional, for a training task).
People are NOT drawn by you: the generator inserts its own people into slots you define. Each scene is two
files in `generator/assets/scenes/`: `NAME.svg` and `NAME.json`.

## SVG contract (check_scene.py enforces it)

- Root: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 800" width="1200" height="800">`.
- Then `<defs>` (gradients only), then ONE `<style>` block with colour classes, e.g.
  `.wall{fill:#d9cbb2} .floor{fill:#8a6a4a} .accent{fill:#2f6f73} .wood{fill:#9b6b43} .fabric{fill:#c0504d}`.
  Use these classes on the big surfaces so the generator can recolour the scene (walls, floor, upholstery,
  tablecloths, awnings, accents). Small details may use literal colours.
- Exactly three top-level groups, in this order:
  - `<g id="bg">` — everything behind the people: sky, walls, windows with a view outside, far furniture, floor.
  - `<g id="mid">` — objects that stand IN FRONT of the back-row people: tables, counters, bar, railings,
    sofa backs, desks, booth counters. Seated people (`sit` slots) are hidden below the waist by these.
  - `<g id="fg">` — optional small things nearest to the camera, drawn over the front people (a cup and plate
    on a near table edge, a leaf). Keep it to the bottom 20% of the frame or leave it empty.
- Allowed: path, rect, circle, ellipse, polygon, polyline, line, g, linearGradient, radialGradient, opacity.
  Forbidden: text, letters, numbers, logos, image, filter, fonts, external links, scripts, people, animals.
- Style: a rich, detailed flat vector illustration with believable perspective and proportions — like a modern
  editorial illustration. Many objects (150–400 elements): furniture, lamps, plants, shelves with items,
  pictures on walls, tableware, window views (sky gradient, buildings or trees outside), floor patterns, soft
  shadows as semi-transparent dark shapes, highlights. No empty flat walls.

## JSON contract

```json
{
  "name": "hotel_restaurant",
  "palette": {"wall": ["#d9cbb2", "#c9d6cf", "#e8ddd0"], "floor": ["#8a6a4a", "#6f6f6f", "#a58560"]},
  "back": [
    {"x": 310, "y": 455, "h": 150, "pose": "sit"},
    {"x": 820, "y": 560, "h": 330, "pose": "stand"}
  ],
  "front": [{"x": 380, "h": 520}, {"x": 820, "h": 500}],
  "sign": {"x": 600, "y": 110, "w": 420, "h": 70}
}
```

- `palette`: for 3–5 of your classes, 3 alternative colours each (first = the one in `<style>`).
- `back`: 4–8 slots for people in the middle distance, at different depths, sizes matching the perspective.
  - `"pose": "sit"` — a person sitting behind a table/counter of the `mid` layer: `y` = the table-top line
    where their waist meets it, `h` = height from the top of the head to the waist. The `mid` object must
    really cover the area below `y` around `x` (about ±0.4·h wide).
  - `"pose": "stand"` — a standing person: `y` = the floor line under the feet, `h` = full height.
  - Typical sizes: a seated person 3 m from camera h≈220, 6 m away h≈130; a standing person 6 m away h≈330.
  - Slots must not overlap each other much, and must not stand inside walls, windows or furniture.
- `front`: 2–3 slots for people close to the camera; they are cut by the bottom edge of the frame.
  `x` = centre, `h` = from the top of the head to the bottom edge (440–560). Spread them across the frame.
- `sign`: a flat place where the generator will put a sign or banner with a name (wall above a counter,
  awning, banner over a booth): centre `x`,`y`, width `w`, height `h`. Leave that area plain (no details
  under it). Use `null` if the scene says "no sign".

## Workflow for each scene

1. Write `NAME.svg` and `NAME.json` (Write tool).
2. Run `python3 generator/assets/check_scene.py NAME /tmp/scene_NAME.png` from the project root
   (`/home/snarov/shared/work/aa-minsk/hackaton1`). It prints format errors and renders the scene with grey
   silhouettes in your `back` slots, pink ones in `front`, a dashed magenta box for `sign`.
3. Open the PNG with the Read tool and look: perspective, slot sizes and positions, `sit` silhouettes
   covered below the waist, nothing ugly or empty. Fix and re-check once or twice, then move on.

Work only inside `generator/assets/scenes/`. Do not read or change other project files. At the end reply with
one line per scene: its name and anything you could not fix.
