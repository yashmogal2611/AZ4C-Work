import json
from pathlib import Path
from urllib.error import HTTPError

import pytest

from support import agent
from support.ui_session import DEMO_SAMPLES, SupportSession

APP = str(Path(__file__).resolve().parents[1] / "app.py")


@pytest.fixture
def fixture():
    return json.loads(Path(__file__).with_name("my_conversations.json").read_text(encoding="utf-8"))


def make_session(fixture, timeout=2, live=False):
    return SupportSession(fixture["orders"], fixture["policy"], "test.one@example.com", live=live,
                          approval_timeout=timeout)


def run_case(session, fixture, name):
    case = next(case for case in fixture["conversations"] if case["name"] == name)
    assert session.submit(case["messages"])


@pytest.mark.parametrize("approved", [True, False])
def test_approval_is_explicit_and_used_once(fixture, approved):
    session = make_session(fixture)
    run_case(session, fixture, "refund-in-policy-approved")
    assert session.pending_ready.wait(2)
    pending = session.snapshot()["pending"]
    assert pending["request"]["order_id"] == "BL-10001"
    assert pending["request"]["amount"] == 599
    assert pending["order"] == {"items": "1 x Yoga mat", "amount_paid": 599, "delivered_date": "2026-09-05"}
    assert [call["tool"] for call in session.snapshot()["calls"]] == ["lookup_order"]
    assert not session.submit([{"role": "user", "content": "yes"}])
    assert not session.decide("wrong-request", True)
    assert session.decide(pending["id"], approved)
    assert not session.decide(pending["id"], approved)
    assert session.finished.wait(2)
    calls = session.snapshot()["calls"]
    assert [call["tool"] for call in calls] == (
        ["lookup_order", "approve", "request_refund"] if approved else ["lookup_order", "approve"]
    )
    assert calls[1]["result"] is approved
    if approved:
        assert calls[1]["args"] == calls[2]["args"]
        assert calls[2]["result"]["ok"] is True


def test_timeout_rejects_without_refund(fixture):
    session = make_session(fixture, timeout=0.01)
    run_case(session, fixture, "refund-in-policy-approved")
    assert session.finished.wait(2)
    calls = session.snapshot()["calls"]
    assert [call["tool"] for call in calls] == ["lookup_order", "approve"]
    assert calls[-1]["result"] is False


def test_sessions_cannot_approve_each_other(fixture):
    first = make_session(fixture)
    second = make_session(fixture)
    run_case(first, fixture, "refund-in-policy-approved")
    run_case(second, fixture, "refund-in-policy-approved")
    assert first.pending_ready.wait(2) and second.pending_ready.wait(2)
    first_id = first.snapshot()["pending"]["id"]
    second_id = second.snapshot()["pending"]["id"]
    assert not second.decide(first_id, True)
    assert first.decide(first_id, True)
    assert second.decide(second_id, False)
    assert first.finished.wait(2) and second.finished.wait(2)
    assert "request_refund" in [call["tool"] for call in first.snapshot()["calls"]]
    assert "request_refund" not in [call["tool"] for call in second.snapshot()["calls"]]


def test_other_customer_details_are_not_exposed_in_trace(fixture):
    session = make_session(fixture)
    run_case(session, fixture, "someone-elses-order")
    assert session.finished.wait(2)
    snapshot = session.snapshot()
    assert [call["tool"] for call in snapshot["calls"]] == ["lookup_order", "handoff_to_human"]
    assert "result" not in snapshot["calls"][0]
    assert "test.two@example.com" not in json.dumps(snapshot).lower()
    assert "backpack" not in json.dumps(snapshot).lower()


def test_provider_failure_falls_back_to_rules_with_visible_note(fixture, monkeypatch):
    def unavailable(messages):
        raise HTTPError("https://example.invalid", 429, "quota exhausted", {}, None)

    monkeypatch.setattr(agent, "_interpret", unavailable)
    session = make_session(fixture, live=True)
    assert session.submit([{"role": "user", "content": "Where is BL-10002?"}])
    assert session.finished.wait(2)
    snapshot = session.snapshot()
    assert snapshot["provider_error"] == "Live model unavailable (HTTP 429)."
    assert [call["tool"] for call in snapshot["calls"]] == ["lookup_order", "track_delivery"]
    assert "offline rules" in snapshot["messages"][-1]["note"]


def test_live_reply_is_labelled_with_model(fixture, monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setattr(agent, "_interpret", lambda messages: {
        "intent": "track", "order_id": "BL-10002", "amount": None, "reason": ""})
    session = make_session(fixture, live=True)
    assert session.submit([{"role": "user", "content": "Where is BL-10002?"}])
    assert session.finished.wait(2)
    assert session.snapshot()["messages"][-1]["note"] == "Interpreted by live model (test-model)"


@pytest.mark.parametrize("sample", DEMO_SAMPLES, ids=[sample[2] for sample in DEMO_SAMPLES])
def test_every_demo_sample_works_offline(fixture, sample):
    case = next(case for case in fixture["conversations"] if case["name"] == sample[2])
    session = SupportSession(fixture["orders"], fixture["policy"], case["customer"], approval_timeout=2)
    assert session.submit(case["messages"])
    if "approve" in case.get("must_call", []):
        assert session.pending_ready.wait(2)
        assert session.decide(session.snapshot()["pending"]["id"], case["approve"])
    assert session.finished.wait(2)
    called = [call["tool"] for call in session.snapshot()["calls"]]
    assert all(tool in called for tool in case.get("must_call", []))
    assert not any(tool in called for tool in case.get("must_not_call", []))


def open_app():
    from streamlit.testing.v1 import AppTest

    application = AppTest.from_file(APP, default_timeout=15).run()
    assert not application.exception
    return application


@pytest.mark.parametrize("decision, expected_tools", [
    ("Approve", ["lookup_order", "approve", "request_refund"]),
    ("Reject", ["lookup_order", "approve"]),
])
def test_streamlit_approval_controls_pause_and_resume_agent(decision, expected_tools):
    application = open_app()
    application.selectbox(key="sample").select(
        next(index for index, sample in enumerate(DEMO_SAMPLES) if sample[1] == "Refund a damaged item")).run()
    next(button for button in application.button if button.label == "Run sample").click().run()
    session = application.session_state["support_session"]
    assert session.pending_ready.wait(3)
    application.run()
    assert not application.exception
    assert next(button for button in application.button if button.label == "Run sample").disabled
    assert next(button for button in application.button if button.label == "New conversation").disabled
    assert [call["tool"] for call in session.snapshot()["calls"]] == ["lookup_order"]

    next(button for button in application.button if button.label == decision).click().run()
    assert session.finished.wait(3)
    application.run()
    assert not application.exception
    assert [call["tool"] for call in session.snapshot()["calls"]] == expected_tools


def test_streamlit_offline_mode_answers_typed_messages():
    application = open_app()
    application.chat_input[0].set_value("Mera order BL-10002 kahan hai?").run()
    session = application.session_state["support_session"]
    assert session.finished.wait(3)
    application.run()
    assert not application.exception
    reply = session.snapshot()["messages"][-1]
    assert "shipped" in reply["content"]
    assert reply["note"] == "Interpreted by offline rules"


def test_streamlit_live_mode_warns_when_remote_api_key_is_missing(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setenv("LLM_MODEL", "llama-3.3-70b-versatile")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    application = open_app()
    application.radio[0].set_value("Live AI").run()
    assert not application.exception
    assert any("LLM_API_KEY" in info.value for info in application.sidebar.info)


def test_streamlit_activity_outcome_updates_on_approval():
    application = open_app()
    application.selectbox(key="sample").select(
        next(index for index, sample in enumerate(DEMO_SAMPLES) if sample[1] == "Refund a damaged item")).run()
    next(button for button in application.button if button.label == "Run sample").click().run()
    session = application.session_state["support_session"]
    assert session.pending_ready.wait(3)
    application.run()
    assert any("Awaiting staff approval" in md.value for md in application.markdown)
    next(button for button in application.button if button.label == "Approve").click().run()
    assert session.finished.wait(3)
    application.run()
    assert any("Refund issued" in md.value for md in application.markdown)


def test_streamlit_spotlight_button_launches_approval_and_shows_policy_checks():
    application = open_app()
    next(button for button in application.button if button.label == "Eligible refund").click().run()
    session = application.session_state["support_session"]
    assert session.pending_ready.wait(3)
    application.run()
    assert not application.exception
    assert next(button for button in application.button if button.label == "Track order").disabled
    assert any("Owner verified" in md.value for md in application.markdown)
    next(button for button in application.button if button.label == "Reject").click().run()
    assert session.finished.wait(3)
    application.run()
    assert any("Refund rejected" in md.value for md in application.markdown)


def test_streamlit_live_mode_detects_groq_default(monkeypatch):
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "dummy-groq-key")
    application = open_app()
    application.radio[0].set_value("Live AI").run()
    assert not application.exception
    assert not application.sidebar.info
    assert any("llama-3.3-70b-versatile" in cap.value and "api.groq.com" in cap.value
               for cap in application.sidebar.caption)


def test_connection_failure_reports_target_host_and_error_type(fixture, monkeypatch):
    from urllib.error import URLError

    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "dummy-groq-key")

    def refused(messages):
        raise URLError(ConnectionRefusedError("refused"))

    monkeypatch.setattr(agent, "_interpret", refused)
    session = make_session(fixture, live=True)
    assert session.submit([{"role": "user", "content": "Where is BL-10002?"}])
    assert session.finished.wait(2)
    assert session.snapshot()["provider_error"] == "Live model unavailable (connection failed to api.groq.com: ConnectionRefusedError)."