# Your first chip

This is the owner-facing walkthrough from a one-sentence idea to a **submission-ready
Tiny Tapeout repository**. It is written for someone who knows RF or analog hardware and
is new to digital HDL. Words in **bold** are in the [glossary](glossary.md).

Siliconsmith's tools write the spec, the tests and the design, then check them. **You**
read the spec, approve it, push the exported folder, pick a **shuttle** and pay on Tiny
Tapeout's website. Siliconsmith never orders, never submits, and never pays.

Layout inside this MCP (place and route, **DRC**, **LVS**, timing) is not built yet.
`export_tt` still writes a Tiny Tapeout-shaped folder. Tiny Tapeout's own GitHub Action
builds the GDS when you push. That is a submission-ready repo, not a chip Siliconsmith
laid out.

For what each check proves, see the [beginner guide](beginner-guide.md). For how to pick
a run, see the [shuttle guide](shuttle-guide.md).

## 1. Pick a small idea

A digital **tile** is small: a 1x1 tile holds roughly a thousand gates. Start with
something modest, such as:

- an 8-bit counter with a count enable
- a small state machine
- a shift register

A working 2.4 GHz radio is not realistic on a Tiny Tapeout tile. SAW and BAW filters
have no open fab path here; see the [acoustic reality note](acoustic-reality.md).

Write the idea in one sentence that names the pins, for example:

> 8-bit counter on uo_out, count enable on ui_in[0]

That sentence is the prompt you give the agent. Keep the tile at **1x1** unless you
decide a bigger one is worth the money. The agent must not change `tiles` for you.

## 2. Install and connect the agent

Follow the [README](../README.md) quick start: Docker that your user can run, Python
3.11+, the pinned toolchain image, and an MCP config for Claude Code, Cursor or Codex.
Then ask the agent to call `toolchain_info`. It should report Docker, the image, and
every tool's version. If the image is missing, pull the tag the README names; the
server never pulls it by itself.

## 3. Create a project

Ask the agent to create a Siliconsmith project for that idea. It calls
`create_project` once (name, front-end, author, description). Pick one **front-end**
per project: Amaranth, MyHDL or Verilog. The project is shaped like a Tiny Tapeout
Verilog repo: `spec.yaml`, the `tt_um_<name>` wrapper, a cocotb test stub.

## 4. Spec, then tests, then the design

The loop is always spec first, then tests, then the design. Ask the agent to start
with `explain('chip-design-loop')`.

1. **`write_spec`.** `spec.yaml` is the contract: clock (`clock_hz`), pin meanings,
   numbered requirements (R1, R2, ...) in your words, and `tiles` (leave at `"1x1"`).
   Read it. If a requirement is wrong, say so before anything else is written.
2. **`write_test`.** cocotb 2.x tests go under `test/` **before** the design. Each
   test's docstring says which requirements it covers (`Covers: R1`). Wait with
   `ClockCycles`, not `Timer`, so the same tests can later run on the **demo board**.
3. **`write_rtl`.** The agent writes only the **core** module, on Tiny Tapeout's pins
   (`clk`, `rst_n`, `ena`, `ui_in`, `uo_out`, `uio_*`). Siliconsmith generates the
   wrapper.

A recorded session of this loop, for the counter prompt above, is in
[docs/demos](demos/README.md).

## 5. Check the design

The agent runs the checks. You do not have to drive them, but you should recognise
the names when `status` lists them:

1. **`emit_verilog`.** Turns Amaranth or MyHDL into Verilog (Verilog passes through),
   checks the pins, regenerates the wrapper, and **lints**. A latch or a signal driven
   twice is an error.
2. **`run_tests`** on **Icarus**, then on **Verilator**. Both must pass. They catch
   different mistakes.
3. **`synthesize`.** Maps the design onto sky130 **standard cells** and reports cell
   count, area and an estimated tile **utilization**. Utilization is an estimate until
   layout exists.
4. **`run_tests` with `gl=true`** (Icarus only). The same tests on those gates. This
   is the check that catches a register with no reset.
5. **`check_equivalence`.** A proof that the gates match the RTL as Yosys reads it.
   "Not proven" is never a pass.
6. **`check_mutation`.** Injects faults and asks whether the tests notice them. A
   green simulation row is not the same as strong tests.
7. **`status`.** Writes `docs/verification.md`. Read that table. `pass` means the
   step ran on the current files. `stale` means a file changed; run it again.

If a test fails, the agent gets the expected and actual values. Do not let it edit a
test to hide a wrong design.

## 6. Approve the spec (your step)

When the table looks right **and** you agree that `spec.yaml` says what you want,
run this in a terminal yourself:

```sh
siliconsmith approve <project folder>
```

It shows the requirements and asks you to type `approve`. No MCP tool can do this.
It is an honest-use convention, not a lock: an agent with a shell could still run
the command. The skills tell it not to.

## 7. Export a submission-ready repo

```sh
siliconsmith export-tt <project folder>
```

The agent can call the same thing as `export_tt`. Either way the folder is always
`export/tt/` inside the project (there is no `repo_dir`). For Amaranth and MyHDL,
`emit_verilog` must have run first: Tiny Tapeout builds only the Verilog in `src/`.
The Python stays under `hdl/` for humans to read.

What lands in `export/tt/`:

- `info.yaml` and `docs/info.md` generated from `spec.yaml` (pin table and how-to-test
  steps)
- `src/` (the core and the `tt_um_<name>` wrapper)
- `test/` (the cocotb tests)
- `.github/workflows/gds.yaml`, pinned to the Tiny Tapeout action and
  tt-support-tools commits in this repo's `tt.lock`
- `bringup/` (microcotb tests for the demo board, **unverified until you run them
  on hardware**)

This is the submission-ready repository. It is not an order. Siliconsmith's CI gate
(`tt-compat.yml`) already runs Tiny Tapeout's `gds`, `precheck` and `gl_test` actions
on the exported counter; that is our check, not your tapeout.

## 8. Push, pick a shuttle, pay by hand

1. Push **only** `export/tt/` to a GitHub repository of your own (the Tiny Tapeout
   app reads that repo, not the Siliconsmith project folder).
2. On GitHub, wait for Tiny Tapeout's Actions (`gds`, `precheck`, `gl_test`) to
   pass. If they fail, fix the design in Siliconsmith, export again, and push.
3. Open [tinytapeout.com](https://tinytapeout.com/) and pick an open **shuttle**.
   The [shuttle guide](shuttle-guide.md) walks through process, tiles, and whether
   a **devkit** is still available. Siliconsmith's digital flow today targets
   sky130.
4. Submit and pay **in the Tiny Tapeout app**, yourself. Do not ask an agent to
   click Buy or Submit.

Siliconsmith never fills in a payment form and never calls Tiny Tapeout's order API.

## Cost

Prices, closing dates and remaining slots change. Do not treat the numbers below as
a quote. Open the official [Tiny Tapeout calculator](https://app.tinytapeout.com/calculator)
when you decide, and **re-check it before any order**.

As of 2026-11-11 the calculator default view showed:

| Item | Price |
| --- | --- |
| Digital tile | €70 |
| Devkit PCB | €300 |
| Worldwide economy shipping | €15 |
| **1 tile + 1 devkit + shipping** | **€385** |

The calculator has shuttle, identity (individual vs company) and design-type
controls that change the total. Early-bird prices are limited and only for
individuals ([tinytapeout.com](https://tinytapeout.com/)). Bigger tiles cost more;
analog pins and analog-height tiles cost extra (see Tiny Tapeout's analog specs).
You get one chip per devkit.

## After the board arrives

When the **demo board** shows up, copy the `bringup/` folder from the export onto
the board and run it (that folder's README). Those tests are **unverified until you
run them on hardware**. Silicon bring-up stays your step; no Siliconsmith tool
records a pass for it. A green simulation is not a working chip.

If a test that passed in simulation fails on the chip, that is a real finding. Do
not edit the test to hide it.

## Honest limits

- Passing simulation, synthesis, gate-level simulation and equivalence is not
  working silicon. Utilization is an estimate. Timing, DRC and LVS come with
  layout (M2), which is not built yet.
- A green `status` table means the agent's own tests passed. `check_mutation`
  asks whether those tests would notice a fault; it does not prove the design is
  right.
- Nothing is ever ordered, submitted or paid for automatically.
- No 2.4 GHz radio, and no SAW/BAW fabrication.

## Where to look next

- [Beginner guide](beginner-guide.md): what each check proves and how to read
  `docs/verification.md`.
- [Shuttle guide](shuttle-guide.md): picking a run, paying by hand, bring-up.
- [Glossary](glossary.md): tile, shuttle, demo board, utilization, and the rest.
- [README](../README.md): install and agent setup.
