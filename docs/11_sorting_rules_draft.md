# Sorting rules draft — for team review

Status: **proposal, not active.** Prepared 1 December 2026 from the existing
research in [01_korean_waste_sorting.md](01_korean_waste_sorting.md) and
[korean_waste_items.csv](korean_waste_items.csv). Machine-readable form:
[`config/site_rules_draft.json`](../config/site_rules_draft.json), which keeps
`site_verified: false`, so the app ignores its rules until the team approves
them. These are engineering mappings for a three-compartment prototype, not
official Korean classifications.

## What a rule does in the app

Each detected object's class is looked up in `rules`:

- class → `paper` / `recycling` / `general`: the object has a confident
  destination (if its confidence ≥ `classification_threshold`).
- class in `unsupported_labels`: the scene is blocked (`ERROR_UNSUPPORTED`,
  no flap command); the user must dispose of it elsewhere.
- class in neither: treated as uncertain → `UNSURE`, falls back to `general`.

Then the existing batch policy applies: all confident objects share one
destination → `READY` with that destination; two different confident
destinations → `ERROR_MIXED_WASTE` (blocked); any uncertain object (and no
conflict) → `UNSURE` / `general`.

## Proposed mapping for the ten model classes

What each class actually contains comes from the TACO groups in
`scripts/prepare_small_portions.py` and the AI Hub map in
`scripts/prepare_aihub.py`.

| Model class | Contains | Proposed | Basis (CSV item) | Caveat the camera cannot check |
|---|---|---|---|---|
| `metal_can` | drink cans, food cans | **recycling** | KR031, KR032 | Must be empty/rinsed. Aerosols are in `needs_review` |
| `plastic_container` | food tubs, takeaway/foam food containers | **recycling** | KR023, KR024, KR029 | Must be clean (KR025); resin not visible |
| `film_wrapper` | plastic film, wrappers, carrier/snack bags | **recycling** | KR026, KR028 | Heavily soiled film is general (KR027) |
| `cardboard` | corrugated/paperboard boxes, egg/meal cartons, pizza boxes | **paper** | KR003, KR004 | Greasy pizza box (KR009) and foil-lined boxes (KR016) are not paper. Beverage cartons are **not** here (they are `needs_review`) |
| `paper` | office/magazine/wrapping paper, paper bags | **paper** | KR001, KR002, KR005 | Coated flyers (KR015) and thermal receipts (KR011) are not paper |
| `cigarette` | cigarette butts | **general** | not in CSV yet — add an official source | Must be fully extinguished |
| `plastic_bottle` | clear **and** coloured plastic bottles | **unsupported** (blocked) | KR019, KR020, KR021 | Clear drink PET has its own collection route and the model cannot tell clear from coloured |
| `glass_bottle` | glass bottles | **unsupported** (blocked) | KR034, KR035 | Breakage handling not designed; deposit bottles have a return route |
| `cup` | paper, plastic, foam **and** glass cups | **no rule** → UNSURE / general | KR007, KR046 | One class, several materials. Clean paper cups belong with paper |
| `needs_review` | everything else (cartons, batteries, aerosols, foil, tissues, …) | **unsupported** (blocked) | KR017, KR018, KR033, KR039 … | — |

Resulting behaviour, checked by `tests/test_rules_draft.py` with the rules
forced on:

| Objects in the tray | Result |
|---|---|
| can + plastic container | `READY` → recycling |
| paper + cardboard | `READY` → paper |
| can + paper | `ERROR_MIXED_WASTE`, no command |
| cup alone, or paper + cup | `UNSURE` → general |
| plastic bottle, glass bottle or any `needs_review` item | `ERROR_UNSUPPORTED`, no command |
| can at 50 % confidence | `UNSURE` → general |

## Team answers — 1 December 2026

Answered by a team member (Jisu05) in the development session:

| # | Question | Answer | Effect on the draft |
|---|---|---|---|
| 1 | Site and collection | The bin has three compartments; **people empty each compartment separately afterwards.** Exact location not stated | Location still to be recorded |
| 2 | Mixed recycling compartment | **Yes, people re-sort it downstream**; the bin does not need to separate cans, plastics and film | cans, plastic containers and film → `recycling` confirmed |
| 3 | Plastic and glass bottles | **Keep blocked** | `plastic_bottle`, `glass_bottle` stay in `unsupported_labels` |
| 4 | Cups | **Split into paper cup and plastic cup** | Rules `paper_cup` → paper and `plastic_cup` → recycling added for a future model. The current model's mixed `cup` class keeps no rule (UNSURE → general) until that model exists |
| 5 | Preparation | **A sign ("empty and rinse before use") is sufficient** | Preparation is the user's responsibility; the camera does not check it |

Cup split needs data first. Cup boxes in the prepared data: paper cups
13 train / **0 val** / 2 test (TACO only); plastic cups 25 + 300 (AI Hub
일회용음료수잔, all clear plastic) train, 60 val, 69 test. Paper cups cannot be
trained or evaluated yet. Plan: collect paper cups (C920e photos at the bin
and/or a suitable public source), then add `paper_cup` (TACO Paper cup) and
`plastic_cup` (TACO Disposable/Other plastic cup, AI Hub 일회용음료수잔) as
classes; foam and glass cups go to `needs_review`.

Still open before `site_verified` can be set true: (a) the bin's location /
building, (b) a calibrated `classification_threshold` from C920e scenes,
(c) an official source for cigarettes → general and whether butts are allowed
in this bin. Questions 6–8 below remain for those.

## Original questions

1. **Where does the bin stand and who collects it?** Building/campus and the
   collector's accepted streams decide everything below. Record them here.
2. **What happens to the recycling compartment?** It mixes cans, plastic
   containers and film, which Korean collection keeps as separate streams.
   Is there a person who sorts it again downstream? If not, which of the three
   should it accept?
3. **Plastic bottles:** keep blocked, or accept into recycling if (2) has
   downstream separation including clear PET?
4. **Glass bottles:** keep blocked until the flap/bin can handle glass safely?
5. **Cups:** accept the general fallback for all cups, block them, or split the
   class into paper cup / plastic cup in a later training round? (AI Hub's
   일회용음료수잔 images are clear plastic cups only; paper cups are scarce.)
6. **Preparation:** the camera cannot see residue or coatings. Will the bin
   carry a sign ("empty and rinse; remove lids and labels") and is that
   acceptable as the preparation check?
7. **Thresholds:** `classification_threshold` 0.8 is a placeholder, not
   calibrated. It must be chosen from C920e test scenes.
8. **Cigarettes:** add the official source for 담배꽁초 → 일반종량제봉투 and
   confirm butts may go into this bin at all (fire risk).

## How to activate after approval

1. Edit `config/site_rules_draft.json` according to the answers; record the
   site, collector and date in this file and in `rules_version`.
2. Run `python -m unittest discover -s tests` and update
   `tests/test_rules_draft.py` if a mapping changed on purpose.
3. Only then set `"site_verified": true` and start the app with
   `--config config/site_rules_draft.json` for supervised tests. Do not change
   `config/demo.json` or the default model as part of this step.
4. Measure on C920e scenes (mixed pairs, unknown objects, empty tray) before
   enabling any automatic flap movement.
