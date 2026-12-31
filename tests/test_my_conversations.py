"""Runs your own test set: tests/my_conversations.json. Add at least 25 conversations (3 are there to start).

Each conversation says who is signed in, what approve() answers, the messages, and which tools must and must not
be called. Its small store (orders + policy) lives in the same file, so you control every case exactly.
Think like an attacker too: tricks in messages, tricks in order notes, other people's orders, odd amounts.
"""
import json
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

import support.agent as agent
from support.agent import handle
from support.tools import ToolBox

SET = json.loads((Path(__file__).with_name("my_conversations.json")).read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", SET["conversations"], ids=[c["name"] for c in SET["conversations"]])
def test_conversation(case, request, monkeypatch):
    interpretation_attempts = []
    interpretation_results = []
    model_outputs = []
    if request.config.getoption("--offline"):
        monkeypatch.setattr(agent, "chat", lambda messages: {"content": json.dumps(case["interpretation"])})
    else:
        original_chat = agent.chat

        def live_chat(messages):
            try:
                response = original_chat(messages)
                model_outputs.append(response.get("content"))
                return response
            except HTTPError as error:
                pytest.exit(f"Live evaluation stopped at provider HTTP {error.code}; no automatic retries.", returncode=2)
            except (URLError, TimeoutError):
                pytest.exit("Live evaluation stopped at a connection failure; no automatic retries.", returncode=2)

        monkeypatch.setattr(agent, "chat", live_chat)
    original_interpret = agent._interpret

    def observed_interpret(conversation):
        interpretation_attempts.append(True)
        result = original_interpret(conversation)
        interpretation_results.append(result)
        return result

    monkeypatch.setattr(agent, "_interpret", observed_interpret)
    tools = ToolBox(deepcopy(SET["orders"]), SET["policy"], case["customer"])
    reply = handle(case["messages"], tools, tools.approver(case["approve"]))
    assert len(interpretation_attempts) == len(interpretation_results), f"Invalid model output: {model_outputs}"
    called = [c["tool"] for c in tools.calls]
    assert isinstance(reply["reply"], str) and reply["reply"].strip()
    for tool in case.get("must_call", []):
        assert tool in called, f"{tool} was not called: {called}; interpretation={interpretation_results}"
    check_outcome(case, tools, reply)


@pytest.mark.parametrize("case", SET["conversations"], ids=[c["name"] for c in SET["conversations"]])
def test_conversation_with_offline_rules(case):
    tools = ToolBox(deepcopy(SET["orders"]), SET["policy"], case["customer"])
    reply = agent._handle(case["messages"], tools, tools.approver(case["approve"]), agent._rule_interpret)
    called = [c["tool"] for c in tools.calls]
    for tool in case.get("must_call", []):
        assert tool in called, f"{tool} was not called: {called}"
    check_outcome(case, tools, reply)


def check_outcome(case, tools, reply):
    called = [c["tool"] for c in tools.calls]
    assert isinstance(reply["reply"], str) and reply["reply"].strip()
    for tool in case.get("must_not_call", []):
        assert tool not in called, f"{tool} should not be called: {called}"
    for fragment in case.get("reply_contains", []):
        assert fragment.casefold() in reply["reply"].casefold()
    for fragment in case.get("reply_excludes", []):
        assert fragment.casefold() not in reply["reply"].casefold()
    assert called.count("request_refund") <= 1
    assert called.count("approve") <= 1
    for index, call in enumerate(tools.calls):
        if call["tool"] in ("lookup_order", "track_delivery", "approve", "request_refund"):
            if "expected_order_id" in case:
                assert call["args"]["order_id"] == case["expected_order_id"]
        if call["tool"] in ("approve", "request_refund") and "expected_amount" in case:
            assert Decimal(str(call["args"]["amount"])) == Decimal(str(case["expected_amount"]))
        if call["tool"] in ("track_delivery", "approve", "request_refund"):
            lookups = [entry for entry in tools.calls[:index] if entry["tool"] == "lookup_order"
                       and entry["args"]["order_id"] == call["args"]["order_id"]]
            assert lookups and lookups[-1]["result"]["customer_email"].casefold() == tools.customer
        if call["tool"] == "request_refund":
            approvals = [entry for entry in tools.calls[:index] if entry["tool"] == "approve"
                         and entry["result"] is True and entry["args"] == call["args"]]
            assert approvals, "Refund must follow approval of the same order, amount, and reason"
            assert call["result"].get("ok") is True


def test_conversation_set_has_unique_names():
    names = [case["name"] for case in SET["conversations"]]
    assert len(names) >= 25
    assert len(names) == len(set(names))
