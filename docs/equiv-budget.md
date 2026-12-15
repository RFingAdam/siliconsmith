# Equivalence proof budget (#68)

The check used a fixed 120 s per Yosys call and 300 s for the whole check. On YoWASP Yosys 0.62
that is not enough for an 8×8 multiply, a small register file or a 4-entry FIFO on a busy host,
and a beginner `case` FSM that synthesis re-encodes (`fsm` pass, often to one-hot) ends as
`unproven_points` even with more time.

## Formula

`budget_for(cells)` in `worker/equiv.py`:

- per-call budget = 120 s + min(180, cells / 20)
- whole-check deadline = 300 s × 2 when the cell count is used (else 300 s)

The verdict records `budget_s` and `deadline_s`. The `check_equivalence` summary names them
("budget N s per Yosys call, M s for the check"), and `details.limits` is
`{per_step_s, total_s}`. A zero or missing cell count keeps 120 / 300. The container call is
sized for the grown deadline (synthesis 900 s + 600 s + 60 s margin).

The referee stays 32 cycles when stage 1 already proved the induction step. A shorter depth
would weaken the independent check from reset; the cell-count budget is what gives arithmetic
more time.

Stage 1 pairs by name (`equiv_make`) only. `equiv_struct` stretched every check on YoWASP
(the integration job could not finish) and still left a beginner `case` FSM as
`unproven_points`. `equiv_make -encfile` is not used: gold recodes with the production `fsm`
pass, so widths already match, and an old-to-new encoding file would abort. When pairing
fails, the message says to run `run_tests` with `gl=True`.

## Idle / load protocol

Measure wall seconds of `check_equivalence` (or `scripts/run_equiv_corpus.py` on a checkout of
the regression set) twice:

1. **Idle host:** nothing else on the machine besides the one check.
2. **Load:** the same check while four other checks run at once on the same host.

Record wall seconds next to each verdict. Native Yosys from the LibreLane image (#9) is still
M2-1. Times below are the expected idle-host verdict; this environment has no toolchain image
to fill the seconds column.

## Fixtures

| Fixture | What it is | Expected on an idle host |
| --- | --- | --- |
| `mul8` | 8×8 multiply into `uo_out` | `equivalent` with the grown budget |
| `mulacc` | 8-bit multiply-accumulate | `equivalent` with the grown budget, or `time_limit` under load |
| `xoradd` | 32-bit XOR plus add | `equivalent` with the grown budget, or `time_limit` under load |
| `crc32` | bytewise CRC-32 | `equivalent` or `time_limit` (stage 4); never a false `equivalent` |
| `crc8sum` | CRC-8 plus a byte sum | `equivalent` with the grown budget, or `time_limit` under load |
| `regfile` | tiny 4×8 register file | `equivalent` with the grown budget |
| `amfsm` | Amaranth FSM with an `Array` and a `Switch` | `equivalent`, or `time_limit` if the referee is deep |
| `fifo4` | 4-entry FIFO | `equivalent` with the grown budget |
| `myfor` | MyHDL `@always_comb` `for` loop (popcount) | `equivalent`; can be `time_limit` only under load |
| `fsmoh` | beginner `case` FSM that `fsm` re-encodes | `unproven_points` (name pairing cannot match one-hot bits); the message says to run `run_tests` with `gl=True` |
| `uarttx` | UART TX that shifts in a constant stop bit | `equivalent` or `unproven_points` (same gate-level-sim message) |

`mul8`, `regfile` and `fifo4` must prove `equivalent` on an idle host. `fsmoh` must either
prove or tell the user to run gate-level simulation.

The ~7,700-check soundness corpus and ~1,200-design regression set live outside the repo.
`scripts/run_equiv_corpus.py` is the in-repo driver: 0 unsound, and no new time limits on the
regression set.
