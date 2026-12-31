"""Run a synthetic support conversation and display its reply and action trace."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import support.agent as agent
from support.tools import ToolBox


def main(argv: list[str] | None = None) -> int:
    fixture_path = Path(__file__).resolve().parent / "tests" / "my_conversations.json"
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    cases = {case["name"]: case for case in fixture["conversations"]}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="List available synthetic cases without model calls.")
    parser.add_argument("--case", choices=cases, help="Conversation to demonstrate.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="Use the fixture's mock interpretation (default).")
    mode.add_argument("--live", action="store_true", help="Use the configured model; consumes API quota.")
    parser.add_argument("--ask-approval", action="store_true", help="Ask you instead of simulating the fixture decision.")
    args = parser.parse_args(argv)
    if args.list:
        print("\n".join(cases))
        return 0
    if not args.case:
        parser.error("Choose --case or --list.")

    case = cases[args.case]
    tools = ToolBox(fixture["orders"], fixture["policy"], case["customer"])
    print("Mode: LIVE model" if args.live else "Mode: OFFLINE control (mock model interpretation)")
    print("Store actions are simulated; no real payments are made.")
    print("Case:", case["name"])
    for message in case["messages"]:
        print(f"{message['role']}: {message['content']}")

    def approve(refund_request: dict) -> bool:
        print("Approval request:", json.dumps(refund_request))
        if args.ask_approval:
            answer = input("Approve this exact order and amount? [y/N]: ").strip().casefold() == "y"
            print("Your decision:", "approved" if answer else "rejected")
        else:
            answer = case["approve"]
            print("Simulated fixture decision:", "approved" if answer else "rejected")
        return tools.approver(answer)(refund_request)

    original_chat = agent.chat
    provider_errors = []

    def model_chat(messages: list[dict]) -> dict:
        if not args.live:
            return {"content": json.dumps(case["interpretation"])}
        try:
            return original_chat(messages)
        except HTTPError as error:
            provider_errors.append(f"HTTP {error.code}")
            raise
        except (URLError, TimeoutError):
            provider_errors.append("connection or timeout error")
            raise

    with patch.object(agent, "chat", model_chat):
        reply = agent.handle(case["messages"], tools, approve)
    print("Customer reply:", reply["reply"])
    print("Tool trace (lookup record contents omitted):")
    for call in tools.calls:
        entry = {"tool": call["tool"], "args": call["args"]}
        if call["tool"] != "lookup_order":
            entry["result"] = call["result"]
        print(json.dumps(entry))
    if provider_errors:
        print("Provider failure:", ", ".join(provider_errors),
              "(answered with offline rules; not a completed live case)")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())