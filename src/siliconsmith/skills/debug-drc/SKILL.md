---
name: debug-drc
description: Use when a layout DRC, antenna or placement report fails, or when you need to read Magic and KLayout DRC counts and try size or density fixes.
---

# Debug DRC after layout

DRC (design rule check) asks whether the polygons on the chip obey the factory's drawing rules: minimum widths, spacings and enclosures. A layout with DRC errors cannot be made. Tiny Tapeout needs 0 DRC from Magic and from KLayout, LVS clean, and antenna results either 0 or reported clearly.

Simulation, lint and synthesis do not run DRC. Layout does.

When `run_layout` and `read_report` are in this server's tool list, use those. If they are not listed, layout is not available in this install: do not run Magic, KLayout, netgen or LibreLane on the host.

## How to read a DRC report

These counts come from place and route (layout), not from simulation. `read_report` with `kind="drc"` returns the worst DRC errors. Also read `kind="antenna"` and `kind="area"`. Counts:

- **Magic DRC** and **KLayout DRC:** two checkers. Both must be 0 for a Tiny Tapeout-ready GDS. They catch overlapping but not identical rules. A skipped checker is not a pass.
- **Antenna:** a long piece of metal that can collect charge during manufacturing and punch through a transistor gate. Nothing to do with radio. The flow inserts diodes; leftover counts must be named, not ignored. See `explain('antenna')`.
- **LVS:** the layout's devices and connections must match the netlist. An LVS fail is more often a tool or wrapper problem than a logic bug. Do not "fix" it by editing GDS.
- **Utilization:** how full the tile really is after placement. Above about 90% routing and DRC struggle; above 100% the design does not fit.

A DRC item names a rule, a layer (for example `met1`, `li`, `nwell`) and a location. Fix the cause (too much logic, too tight a pack, a long bus), not one polygon by hand.

## Placement overflow and density

If layout fails at placement (GPL-0302, or a utilization / "too full" error):

1. **Make the design smaller.** Fewer bits, no wide multipliers, one shared piece of logic over several clocks. `synthesize` already estimates fill; a 1x1 tile is 161.00 x 111.52 um (from Tiny Tapeout's `tile_sizes.yaml`), roughly a thousand gates.
2. **Raise `PL_TARGET_DENSITY_PCT` a little.** That is the LibreLane 3 name: a percent. Tiny Tapeout starts at 60; values up to about 80 are the usual ceiling when global placement fails with GPL-0302. Do not use the old OpenLane 1 name `PL_TARGET_DENSITY` (a fraction such as 0.6). Pass the new value as `run_layout` `config_overrides`. Never edit `src/config.json` (it is not writable; `CLOCK_PERIOD` comes from `spec.yaml`).
3. **Raise tiles only if the design really needs more area.** 1x2 is 161.00 x 225.76 um; 2x2 is 334.88 x 225.76 um. The allowed names are the keys in `tile_sizes.yaml` (1x1, 1x2, 2x2, 3x2, 3x4, 4x2, 4x4, 5x4, 6x2, 6x4, 8x2, 8x4). Bigger tiles cost the owner money: ask, never change `tiles` yourself. Headless: write `open_questions` and keep the current tile.

Lowering the clock does not make the design smaller. Pipelining can, if it lets you drop parallel copies of the same logic; otherwise it adds registers and can make fill worse.

## Routing shorts and spacing

If placement succeeded but routing DRC is not 0 (shorts, spacing, off-grid):

- **Lower `PL_TARGET_DENSITY_PCT` a little** so the router has channels. This is the opposite of a placement overflow. Stay high enough that the cells still fit the die.
- Shrink wide buses or logic that fans out across the whole tile.
- A bigger tile can give the router room; that is the owner's call.

Do not turn DRC off. Do not set `RUN_KLAYOUT_DRC` or `RUN_MAGIC_DRC` to 0. Do not hand-edit GDS.

## Antenna counts

Antenna violations: a long wire on a high metal, connected to a gate, with no discharge diode. LibreLane usually inserts antenna diodes. If some remain after a full layout, re-run layout before changing the RTL. If they persist, shrinking a huge bus or splitting a long chain can help. Never ignore a leftover count: report the number and the layers.

For the picture of the layout, `render_layout` (when listed) is the next step after the counts are 0.

## When to stop

- At most 8 layout-debug loops on the same DRC signature, then stop and report the Magic, KLayout, LVS and antenna counts, the top rules, and what you tried.
- Never change `tiles` yourself. Ask the owner.
- Never fake a pass: do not disable checkers, do not hand-edit GDS, do not treat a skipped checker as 0.
- Use only the tools this server lists. Submitting to a shuttle, and paying, is always the owner's step.
