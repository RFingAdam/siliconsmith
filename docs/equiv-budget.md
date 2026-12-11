# Equivalence proof budget (#68)

The check used a fixed 120 s per Yosys call and 300 s for the whole check. On YoWASP Yosys 0.62
that is not enough for an 8×8 multiply, a small register file or a 4-entry FIFO on a busy host,
and a beginner `case` FSM that synthesis re-encodes (`fsm` pass, often to one-hot) ends as
`unproven_points` even with more time.

## Formula

`budget_for(cells)` in `worker/equiv.py`:

- per-call budget = 120 s + min(180, cells / 20)
- whole-check deadline = 300 s × 2 when the cell count is used (else 300 s)

The verdict records `budget_s` and `deadline_s`. A zero or missing cell count keeps 120 / 300.

The referee stays 32 cycles when stage 1 already proved the induction step. A shorter depth
would weaken the independent check from reset; the cell-count budget is what gives arithmetic
more time.

## Fixtures

| Fixture | What it is | Expected on an idle host |
| --- | --- | --- |
| `mul8` | 8×8 multiply into `uo_out` | `equivalent` with the grown budget |
| `regfile` | tiny 4×8 register file | `equivalent` with the grown budget |
| `fifo4` | 4-entry FIFO | `equivalent` with the grown budget |
| `fsmoh` | beginner `case` FSM that `fsm` re-encodes | `unproven_points` if pairing fails; the message says to run `run_tests` with `gl=True` |

Idle-host and four-at-once load times are not in this file: this environment has no Yosys
image. Measure them with `scripts/run_equiv_corpus.py` on a checkout of the regression set,
once on an idle host and once with four other checks on the same host, and record wall seconds
next to each verdict. The formula above is the change; native Yosys from the LibreLane image
(#9) is still M2-1.
