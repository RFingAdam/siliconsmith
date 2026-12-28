# Siliconsmith documentation

## Suggested reading order for a newcomer

1. [The top-level README](../README.md): what Siliconsmith is, install, and how to connect your
   agent.
2. [Beginner guide](beginner-guide.md): the design loop in plain English, what each check proves
   and does not prove, synthesis and gate-level simulation explained, and your own steps
   (approving the spec, and submitting by hand).
3. [Your first chip](first-chip.md): step by step from a one-sentence idea to a
   submission-ready Tiny Tapeout repo, including a dated cost snapshot. You still submit and
   pay by hand.
4. [Glossary](glossary.md): 55 terms with RF comparisons. Keep it open alongside the beginner
   guide and the demos. The `explain` tool serves the same text to your agent.
5. [Recorded demos](demos/README.md): real agent sessions, start to finish, with how they are
   isolated and verified and a list of every attempt.
6. Your own project's `docs/verification.md`: the validation table that `status` writes. The
   beginner guide explains how to read it.

## All documents

| Document | What it is for |
| --- | --- |
| [Beginner guide](beginner-guide.md) | For engineers who know RF and analog hardware and are new to digital design. |
| [Your first chip](first-chip.md) | Idea to a submission-ready Tiny Tapeout repo, plus a dated calculator snapshot. You submit by hand. |
| [Shuttle guide](shuttle-guide.md) | How you pick a Tiny Tapeout run, pay by hand, and run bring-up tests on the demo board. |
| [Glossary](glossary.md) | Plain-English meanings of the chip-design and Tiny Tapeout terms Siliconsmith uses. |
| [Analog reality](analog-reality.md) | Bluetooth-style mixed-signal map: digital vs RF halves onto what this repo can actually build. A 2.4 GHz radio is a non-goal. |
| [Acoustic reality](acoustic-reality.md) | What SAW/BAW devices are, why they are not Tiny Tapeout parts, and what each solver can do. Simulation only. |
| [openEMS acoustic scope](../examples/acoustic/openems-scope/README.md) | S1-2: openEMS is electromagnetic FDTD, not a SAW/BAW solver; written decision not to run it on this track. |
| [Recorded demos](demos/README.md) | Headless Claude Code sessions that design a counter with only Siliconsmith's tools. |
| [Agent benchmark](agent-benchmark.md) | About ten prompts through the MCP loop for a chosen model. Manual trigger only. |
| [PLAN.md](../PLAN.md) | The architecture, the [threat model and sandbox](../PLAN.md#51-threat-model-and-sandbox), the [validation sequence](../PLAN.md#57-validation-sequence), and every milestone with its acceptance criteria. |
| [ISSUES.md](../ISSUES.md) | Every issue, with acceptance boxes that are ticked as they are met. |
| [CONTRIBUTING.md](../CONTRIBUTING.md) | Dev setup, the checks CI runs, and the license and sign-off rules. |
| [SECURITY.md](../SECURITY.md) | How to report a vulnerability privately, and what is in and out of scope. |
| [THIRD_PARTY_LICENSES.md](../THIRD_PARTY_LICENSES.md) | Every open-source tool used or planned, its verified license, and how it is run. |
| [NOTICE](../NOTICE) | Copyright and attributions. |
| [CLAUDE.md](../CLAUDE.md) | Rules for AI agents and anyone implementing a milestone in this repository. |
| [equiv-yosys-elab.md](equiv-yosys-elab.md) | Spike: Yosys 0.62 `write_rtlil` dump used to compare elaboration with the simulator (#67). |
| [equiv-budget.md](equiv-budget.md) | Proof budget from cell count, idle/load protocol, and the FSM re-encode limit (#68). |

## The skills the agent reads

The agent gets its guidance from ten skills, served through the `explain` tool. You can read
them here too:

- [chip-design-loop](../src/siliconsmith/skills/chip-design-loop/SKILL.md): the whole loop. The
  agent reads this first.
- [tt-rules](../src/siliconsmith/skills/tt-rules/SKILL.md): Tiny Tapeout's pins, the core and
  wrapper split, size and clock limits, and honest limits.
- [amaranth-style](../src/siliconsmith/skills/amaranth-style/SKILL.md): writing designs in
  Amaranth 0.5.
- [myhdl-style](../src/siliconsmith/skills/myhdl-style/SKILL.md): writing designs in MyHDL 0.11.
- [cocotb2-tests](../src/siliconsmith/skills/cocotb2-tests/SKILL.md): writing cocotb 2.1 tests,
  including how to convert cocotb 1.x examples.
- [tt-bringup](../src/siliconsmith/skills/tt-bringup/SKILL.md): ClockCycles tests for the demo
  board, microcotb, and the owner's shuttle step.
- [debug-timing](../src/siliconsmith/skills/debug-timing/SKILL.md): how to read a layout timing
  report (WNS, TNS, worst paths) and the usual fixes.
- [debug-drc](../src/siliconsmith/skills/debug-drc/SKILL.md): how to read Magic and KLayout DRC
  counts, antenna and placement failures, and the usual size and density fixes.
- [analog-reality](../src/siliconsmith/skills/analog-reality/SKILL.md): the digital/analog split,
  the Bluetooth-style SoC map, what is realistic on Tiny Tapeout, and the analog/RF issues.
  Analog is not "docs only." See also [analog-reality.md](analog-reality.md).
- [acoustic-reality](../src/siliconsmith/skills/acoustic-reality/SKILL.md): SAW/BAW devices are
  not CMOS Tiny Tapeout parts; Mason/BVD, Elmer and openEMS, simulation only.
