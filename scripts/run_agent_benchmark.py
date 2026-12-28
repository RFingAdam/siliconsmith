# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Run the M4-5 agent benchmark (MCP loop, chosen model, pass rate / cost report).

    uv run python scripts/run_agent_benchmark.py --list
    uv run python scripts/run_agent_benchmark.py --model gpt-4.1 --provider openai --out report.json

Needs OPENAI_API_KEY or ANTHROPIC_API_KEY. The GitHub workflow is workflow_dispatch only.
"""

from __future__ import annotations

import sys

from siliconsmith.eval.run import main

if __name__ == "__main__":
    sys.exit(main())
