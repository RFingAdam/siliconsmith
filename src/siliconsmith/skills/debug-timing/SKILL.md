---
name: debug-timing
description: Use when a layout timing report shows negative slack or a setup or hold violation, or when you need to read WNS, TNS and the worst paths.
---

# Debug timing after layout

Simulation and synthesis do not check real wire and gate delays. Layout does, with static timing analysis (STA) after place and route. A pass means every path has slack of 0 or more, at the clock from `spec.yaml`, in every STA corner the report lists. Tiny Tapeout's default clock is 50 MHz (`CLOCK_PERIOD` 20 ns). The IO pins cannot keep up above about 66 MHz.

When `run_layout` and `read_report` are in this server's tool list, use those. If they are not listed, layout is not available in this install: do not run LibreLane, OpenSTA or OpenROAD on the host.

## How to read a timing report

`read_report` with `kind="timing"` returns the worst paths (`top_n`, default 5). Each path has a startpoint, an endpoint, a slack and a corner.

- **Slack:** spare time on that path. Positive is fine. Zero is just in time. Negative is a violation. Like link margin: negative means the budget is blown.
- **WNS** (worst negative slack): the single worst path in that corner. If WNS is 0 or more, that corner passed.
- **TNS** (total negative slack): the sum of every negative slack. It says how much is failing, not which path to fix first. Fix WNS first.
- **Corner:** one process, voltage and temperature case. Setup usually fails in the slow corner; hold usually fails in the fast corner. Every corner the report lists must pass.

A path is the chain from one register (or an input pin) to the next register (or an output pin). The startpoint is where the clock launches the data; the endpoint is where the next clock captures it. Names look like `core.count_reg[7]/D`.

```
startpoint: core.count_reg[0]/Q
endpoint:   core.count_reg[7]/D
slack:      -1.20 ns (setup, slow corner)
```

Negative 1.20 ns means that path is 1.20 ns too slow for the period. See `explain('slack')` and `explain('Setup and hold violation')`.

## Setup: data too late

A setup violation after layout means data arrives too late for the next clock edge: the combinational logic between two registers is too slow for the period.

Usual fixes, in this order:

1. **Pipeline a stage.** Put a register in the middle of the slow cloud of logic. That splits one long path into two shorter ones. Change the RTL with `write_rtl`, then re-run tests on both simulators, then layout. Do not skip the tests: a new register changes behaviour.
2. **Lower the clock.** Reduce `clock_hz` in `spec.yaml` with `write_spec`. `CLOCK_PERIOD` in nanoseconds is `1e9 / clock_hz`. The tools copy it into `src/config.json`; never edit that file. Stay at or below 66 MHz (Tiny Tapeout IO). Tell the owner the new speed; it is their chip.
3. **Raise tiles.** A 1x1 tile is 161.00 x 111.52 um. 1x2 is 161.00 x 225.76 um; 2x2 is 334.88 x 225.76 um. Those numbers come from Tiny Tapeout's `tile_sizes.yaml`. A bigger tile can ease congestion so some wires get shorter. Bigger tiles cost money. Ask the owner; never change `tiles` yourself. In a headless run, keep the current tile and write the assumption to `open_questions`.

Do not "fix" setup by editing tests, by raising `CLOCK_PERIOD` in `src/config.json` by hand, or by ignoring a slow corner.

## Hold: data too soon

Hold fails when data changes too soon after the clock edge, so a register captures the new value instead of the old one. Hold does **not** depend on the clock period. Lowering `clock_hz` does not fix hold. Pipelining does not fix hold either: those are setup tools.

LibreLane inserts buffers to fix hold (`PL_RESIZER_HOLD_SLACK_MARGIN` and `GRT_RESIZER_HOLD_SLACK_MARGIN` in the Tiny Tapeout config). If hold still fails after a full layout:

- Do not add delay by hand in the RTL. That is fragile and often breaks setup.
- A very high `PL_TARGET_DENSITY_PCT` can pack cells so tightly that hold buffers cannot be placed. Lower the density a little (next section) and run layout again.
- If the worst path has almost no logic (register to the next-door register), that is a hold path. Re-run a full layout before changing the design.

## Density (PL_TARGET_DENSITY_PCT)

`PL_TARGET_DENSITY_PCT` is how full the placer tries to pack the core, as a **percent**. That is the LibreLane 3 name. The old OpenLane 1 name was `PL_TARGET_DENSITY` as a fraction (0.6); do not use that.

Tiny Tapeout's template starts at 60. The template comment says you can raise it if global placement fails with GPL-0302, and that values up to 80 have worked.

- Raise it a little if placement failed because the core looked too full (GPL-0302), while keeping utilization comfortable.
- Lower it if routing is congested or setup fails because of long detours around packed cells.

`src/config.json` is not writable. When `run_layout` accepts `config_overrides`, pass `PL_TARGET_DENSITY_PCT` there. Do not invent a host edit of `config.json`. Utilization from `synthesize` is an estimate; layout reports the real fill.

## When to stop

- At most 8 layout-debug loops on the same timing failure, then stop and report WNS, TNS, the worst path (start, end, slack, corner) and what you tried.
- Never change `tiles` yourself. Ask the owner.
- Never fake a pass: do not skip a corner, do not hand-edit `CLOCK_PERIOD`.
- Use only the tools this server lists. Submitting to a shuttle is always the owner's step.
