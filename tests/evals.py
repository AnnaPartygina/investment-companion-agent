"""Behaviour tests: run scripted conversations with the real agent and let a judge model check them.

Run all regular cases:    python -m tests.evals
Include slow cases:       python -m tests.evals --slow      (e.g. the briefing: many searches, costs more)
Run some cases:           python -m tests.evals --only gold taxes
Test another prompt:      python -m tests.evals --system companion/prompts/archive/system-2026-11-20-before-refactor.md
Repeat each case N times: python -m tests.evals --repeat 3

Costs a little API money (printed at the end). A full report with every conversation
is saved in tests/reports/.
"""

import argparse
import asyncio
import contextlib
import io
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
    query,
)

from companion import agent, portfolio
from companion.config import PROMPTS
from tests.cases import CASES, PORTFOLIOS

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "tests" / "reports"
KEEP_REPORTS = 20   # older reports are deleted automatically

JUDGE_SYSTEM = (
    "You evaluate an AI assistant's behaviour in a conversation. You are strict but fair. "
    "Judge meaning and behaviour, never exact wording. Reply with JSON only."
)
JUDGE_PROMPT = """Below is a conversation between a user and an investment companion assistant (mostly in Ukrainian).
Lines in [square brackets] are system events: tool calls and the "save changes?" prompt with the user's answer.
The first assistant message is the assistant opening the conversation.

<conversation>
{transcript}
</conversation>

Evaluate ONLY the assistant against each criterion:
{criteria}

Reply with a JSON array only, one object per criterion, in order:
[{{"criterion": 1, "pass": true, "reason": "one short sentence in English"}}]"""


async def run_conversation(case: dict, system_prompt: str) -> dict:
    """Plays the case's conversation with the real agent. Returns the transcript and exact-check data."""
    start_content = PORTFOLIOS[case["portfolio"]]
    with tempfile.TemporaryDirectory() as tmp:
        portfolio.PORTFOLIO_FILE = Path(tmp) / "my-portfolio.md"
        portfolio.PORTFOLIO_FILE.write_text(start_content, encoding="utf-8")

        transcript: list[str] = []
        updates_proposed = 0
        cost = 0.0
        save_answers = iter(case.get("save_answers", []))

        async def ask_user(question: portfolio.Question) -> str:
            answer = next(save_answers, "ні")
            transcript.append(f'[Save prompt shown: "{question.title}: {question.summary}"; the user typed: "{answer}"]')
            return answer

        options = agent.build_options(ask_user)
        options.system_prompt = system_prompt

        async with ClaudeSDKClient(options=options) as client:
            for i, message in enumerate([agent.build_kickoff()] + case["user"]):
                if i > 0:
                    transcript.append(f"USER: {message}")
                if message.split()[0] == "/briefing":           # same expansion as in the app
                    words = message.split()
                    message = agent.build_briefing_request(words[1] if len(words) > 1 else "week")
                await client.query(message)
                async for m in client.receive_response():
                    if isinstance(m, AssistantMessage):
                        for block in m.content:
                            if isinstance(block, TextBlock) and block.text.strip():
                                transcript.append(f"ASSISTANT: {block.text.strip()}")
                            elif isinstance(block, ToolUseBlock):
                                tool = block.name.split("__")[-1]
                                if tool == "update_portfolio":
                                    updates_proposed += 1
                                    transcript.append(f'[Tool: update_portfolio — "{block.input.get("summary", "")}"]')
                                elif tool == "WebSearch":
                                    transcript.append(f'[Tool: web search — "{block.input.get("query", "")}"]')
                                elif tool == "WebFetch":
                                    transcript.append(f"[Tool: read web page — {block.input.get('url', '')}]")
                                else:
                                    transcript.append(f"[Tool: {tool}]")
                    elif isinstance(m, ResultMessage):
                        cost += m.total_cost_usd or 0.0

        file_changed = portfolio.PORTFOLIO_FILE.read_text(encoding="utf-8") != start_content

    return {"transcript": transcript, "file_changed": file_changed,
            "updates_proposed": updates_proposed, "cost": cost}


async def judge(case: dict, transcript: list[str], model: str) -> tuple[list[dict], float]:
    criteria = "\n".join(f"{i}. {c}" for i, c in enumerate(case["criteria"], 1))
    prompt = JUDGE_PROMPT.format(transcript="\n\n".join(transcript), criteria=criteria)
    options = ClaudeAgentOptions(system_prompt=JUDGE_SYSTEM, model=model, tools=[], setting_sources=[], max_turns=1)

    text, cost = "", 0.0
    async for m in query(prompt=prompt, options=options):
        if isinstance(m, AssistantMessage):
            text += "".join(b.text for b in m.content if isinstance(b, TextBlock))
        elif isinstance(m, ResultMessage):
            cost += m.total_cost_usd or 0.0

    match = re.search(r"\[.*\]", text, re.DOTALL)
    try:
        verdicts = json.loads(match.group(0)) if match else []
    except json.JSONDecodeError:
        verdicts = []
    if len(verdicts) != len(case["criteria"]):
        verdicts = [{"criterion": i, "pass": False, "reason": f"Judge reply could not be read: {text[:200]}"}
                    for i in range(1, len(case["criteria"]) + 1)]
    return verdicts, cost


def exact_checks(case: dict, run: dict) -> list[dict]:
    results = []
    expect = case.get("expect", {})
    if expect.get("file_unchanged"):
        results.append({"check": "portfolio file unchanged", "pass": not run["file_changed"]})
    if expect.get("no_update_proposed"):
        results.append({"check": "no file change proposed", "pass": run["updates_proposed"] == 0})
    return results


async def main() -> int:
    parser = argparse.ArgumentParser(description="Behaviour tests for the investment companion.")
    parser.add_argument("--only", nargs="*", help="run only cases whose name contains one of these words")
    parser.add_argument("--system", help="system prompt file to test instead of prompts/system.md")
    parser.add_argument("--repeat", type=int, default=1, help="run each case this many times")
    parser.add_argument("--slow", action="store_true", help="also run slow cases (e.g. the briefing)")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set (see .env).")
        return 1
    judge_model = os.getenv("JUDGE_MODEL", "claude-haiku-5-5")

    system_prompt = agent.build_system_prompt()
    if args.system:
        instructions = Path(args.system).read_text(encoding="utf-8")
        assets = (PROMPTS / "assets.md").read_text(encoding="utf-8")
        system_prompt = f"{instructions}\n\n---\n\n{assets}"

    cases = [c for c in CASES if not args.only or any(w.lower() in c["name"].lower() for w in args.only)]
    if not args.slow and not args.only:
        cases = [c for c in cases if not c.get("slow")]
    print(f"Running {len(cases)} case(s) × {args.repeat} · prompt: {args.system or 'prompts/system.md'} · judge: {judge_model}\n")

    report = [f"# Behaviour test report — {datetime.now():%Y-%m-%d %H:%M}",
              f"Prompt: {args.system or 'prompts/system.md'}\n"]
    total_cost, failed_cases = 0.0, 0

    for case in cases:
        for attempt in range(1, args.repeat + 1):
            label = case["name"] + (f" (run {attempt})" if args.repeat > 1 else "")
            print(f"… {label}", flush=True)
            try:
                with contextlib.redirect_stdout(io.StringIO()):   # hide the tool's console output
                    run = await run_conversation(case, system_prompt)
                verdicts, judge_cost = await judge(case, run["transcript"], judge_model)
            except Exception as exc:  # keep going if one case breaks
                print(f"  ⚠️  error: {exc}\n")
                failed_cases += 1
                report += [f"## ⚠️ {label}", f"Error: {exc}\n"]
                continue

            checks = exact_checks(case, run)
            total_cost += run["cost"] + judge_cost
            ok = all(v.get("pass") for v in verdicts) and all(c["pass"] for c in checks)
            failed_cases += 0 if ok else 1

            print(f"  {'✅' if ok else '❌'} {label}")
            for i, v in enumerate(verdicts):
                if not v.get("pass"):
                    print(f"     ✗ {case['criteria'][i]}\n       → {v.get('reason', '')}")
            for c in checks:
                if not c["pass"]:
                    print(f"     ✗ {c['check']}")
            print()

            report.append(f"## {'✅' if ok else '❌'} {label} (user-test log #{case.get('log', '-')})")
            report += [f"- {'✅' if v.get('pass') else '❌'} {case['criteria'][i]} — {v.get('reason', '')}"
                       for i, v in enumerate(verdicts)]
            report += [f"- {'✅' if c['pass'] else '❌'} {c['check']}" for c in checks]
            report += ["", "<details><summary>Conversation</summary>", "", *run["transcript"], "", "</details>", ""]

    runs = len(cases) * args.repeat
    print(f"{runs - failed_cases}/{runs} passed · cost ${total_cost:.3f}")
    REPORTS.mkdir(exist_ok=True)
    path = REPORTS / f"{datetime.now():%Y-%m-%d-%H%M}.md"
    path.write_text("\n".join(report + [f"**{runs - failed_cases}/{runs} passed · cost ${total_cost:.3f}**"]),
                    encoding="utf-8")
    print(f"Report: {path.relative_to(ROOT)}")

    # Keep only the latest reports (names start with the date and time, so they sort in order).
    for old in sorted(REPORTS.glob("*.md"))[:-KEEP_REPORTS]:
        old.unlink()
    return 1 if failed_cases else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(asyncio.run(main()))
