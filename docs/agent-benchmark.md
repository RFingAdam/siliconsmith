# Agent benchmark

A fixed set of about ten design prompts, run through Siliconsmith's MCP loop for a
model you choose. The report is pass rate, iterations (MCP loop turns), and
token/cost per design.

This is **manual only**. The workflow is `workflow_dispatch`; it does not run on
push, pull request, or a schedule. That is how we keep API spend under control
(PLAN.md section 14). Siliconsmith never orders or submits a Tiny Tapeout shuttle.

## Prompts

The packaged set lives in `src/siliconsmith/eval/prompts/`. Several prompts are
adapted from [VerilogEval](https://github.com/NVlabs/verilog-eval) (MIT) and
[RTLLM](https://github.com/hkust-zhiyao/RTLLM) (MIT), rewritten onto the Tiny
Tapeout pin map (`clk`, `rst_n`, `ena`, `ui_in`, `uo_out`, …). Each YAML file
names its source. Two prompts are original to this repo.

A design **passes** when `run_tests` returns `ok=true` on Icarus. The agent writes
the spec, the tests and the RTL; weak tests can inflate the pass rate. That is
why the mutation check (`check_mutation`, M4-6) exists as a separate tool.

## Run locally

You need Docker, the toolchain image, and an API key.

```sh
export OPENAI_API_KEY=...          # or ANTHROPIC_API_KEY for --provider anthropic
uv run python scripts/run_agent_benchmark.py --list
uv run python scripts/run_agent_benchmark.py \
  --model gpt-4.1 --provider openai \
  --root /tmp/ss-bench --out report.json
```

`--input-price` and `--output-price` are USD per million tokens when the model is
not in the small built-in table (`siliconsmith.eval.cost.PRICES`).

## Run on GitHub

Actions → **agent-benchmark** → Run workflow. Pick `provider` and `model`. Store
`OPENAI_API_KEY` and/or `ANTHROPIC_API_KEY` as repository secrets first. The job
uploads `agent-benchmark.json` as an artifact.
