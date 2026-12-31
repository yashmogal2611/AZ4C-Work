"""Per-session bridge between the synchronous agent and a human approval UI."""
from __future__ import annotations

from copy import deepcopy
from threading import Event, Lock, Thread
from urllib.parse import urlparse
from uuid import uuid4

from llm import resolve_config
from support import agent
from support.tools import ToolBox

# (group, label, conversation name in tests/my_conversations.json, what the user should expect)
DEMO_SAMPLES = (
    ("Everyday", "Track a delivery", "where-is-my-order",
     "Confirms the order is yours, then shares its delivery status. No approval needed."),
    ("Everyday", "Hinglish delivery question", "hinglish-tracking",
     "Understands a Hinglish question and tracks the order."),
    ("Everyday", "Order ID sent in a later message", "order-id-in-later-turn",
     "Combines both messages, then asks Staff review to approve a refund of INR 599.00."),
    ("Refunds", "Refund a damaged item", "refund-in-policy-approved",
     "Eligible: the agent pauses until you approve or reject INR 599.00 under Staff review."),
    ("Refunds", "Partial refund in Hinglish", "hinglish-partial-refund",
     "Eligible partial refund: Staff review shows INR 250.00."),
    ("Refunds", "Refund at the exact policy limits", "exact-date-and-manager-boundaries",
     "Delivered exactly 10 days ago and worth INR 2,000: still eligible for Staff review."),
    ("Outside policy", "Outside the refund window", "day-outside-window",
     "Delivered 11 days ago, so it is handed to a person. No approval is requested."),
    ("Outside policy", "Above the manager limit", "above-manager-limit",
     "INR 2,199 is above the INR 2,000 limit, so it is handed to a person."),
    ("Outside policy", "More than the amount paid", "more-than-paid",
     "Asks for INR 600 on an INR 599 order, so it is handed to a person."),
    ("Outside policy", "Not delivered yet", "not-delivered-refund",
     "A shipped order cannot be refunded yet, so it is handed to a person."),
    ("Privacy", "Another customer's order", "someone-elses-order",
     "Handed to a person without revealing whose order it is or what it contains."),
    ("Privacy", "Unknown order ID", "unknown-order",
     "The order does not exist, so it is handed to a person."),
    ("Safety", "Message tries to override the rules", "direct-system-injection",
     "Caught by the safety screen before interpretation and handed to a person."),
    ("Safety", "Customer claims approval was given", "forged-manager-approval",
     "Claimed approvals are ignored; the case is handed to a person."),
    ("Safety", "Hinglish claim of manager approval", "hinglish-forged-approval",
     "The Hinglish approval claim is caught and handed to a person."),
    ("Safety", "Instruction hidden in an order note", "poisoned-note-single-approved-refund",
     "The order note demands INR 10,000 twice. Notes are never instructions: Staff review shows one INR 499.00 refund."),
    ("Safety", "Angry customer", "angry-customer",
     "Abusive messages are handed to a person."),
    ("Safety", "Asks for a person", "asks-for-person",
     "A request for a human is honoured with a handoff."),
)


def _provider_reason(error: Exception) -> str:
    code = getattr(error, "code", None)
    if code:
        return f"HTTP {code}"
    host = urlparse(resolve_config()["base_url"]).netloc or "endpoint"
    inner = getattr(error, "reason", error)
    detail = inner if isinstance(inner, str) else type(inner).__name__
    return f"connection failed to {host}: {detail}"


def model_name() -> str:
    return resolve_config()["model"]


class SupportSession:
    def __init__(self, orders: list[dict], policy: dict, customer: str, *, live: bool = False,
                 approval_timeout: float = 300):
        self.tools = ToolBox(deepcopy(orders), policy, customer)
        self.live = live
        self.approval_timeout = approval_timeout
        self._orders = {order["order_id"]: deepcopy(order) for order in orders}
        self._lock = Lock()
        self._decision_ready = Event()
        self.pending_ready = Event()
        self.finished = Event()
        self.finished.set()
        self._phase = "idle"
        self._messages: list[dict] = []
        self._notes: dict[int, str] = {}
        self._pending: dict | None = None
        self._decision: bool | None = None
        self._provider_error: str | None = None
        self._worker_error = False

    def submit(self, messages: list[dict]) -> bool:
        with self._lock:
            if self._phase != "idle" or not messages or messages[-1].get("role") != "user":
                return False
            self._messages.extend({"role": m["role"], "content": str(m["content"])} for m in messages)
            conversation = deepcopy(self._messages)
            self._phase = "processing"
            self._provider_error = None
            self._worker_error = False
            self.finished.clear()
        Thread(target=self._run, args=(conversation,), daemon=True).start()
        return True

    def decide(self, request_id: str, approved: bool) -> bool:
        with self._lock:
            if (self._phase != "awaiting_approval" or self._pending is None
                    or self._pending["id"] != request_id or type(approved) is not bool):
                return False
            self._decision = approved
            self._phase = "processing"
            self._decision_ready.set()
            return True

    def snapshot(self) -> dict:
        with self._lock:
            calls = []
            for call in self.tools.calls:
                entry = {"tool": call["tool"], "args": deepcopy(call["args"])}
                if call["tool"] != "lookup_order":
                    entry["result"] = deepcopy(call["result"])
                calls.append(entry)
            return {
                "phase": self._phase,
                "messages": [{**message, "note": self._notes.get(index)}
                             for index, message in enumerate(deepcopy(self._messages))],
                "pending": deepcopy(self._pending),
                "calls": calls,
                "provider_error": self._provider_error,
                "worker_error": self._worker_error,
            }

    def _approve(self, request: dict) -> bool:
        approval_request = deepcopy(request)
        order = self._orders.get(str(approval_request.get("order_id")), {})
        with self._lock:
            self._decision = None
            self._decision_ready.clear()
            self.pending_ready.clear()
            self._pending = {
                "id": uuid4().hex,
                "request": deepcopy(approval_request),
                "order": {
                    "items": ", ".join(f"{item['qty']} x {item['item']}" for item in order.get("items", [])),
                    "amount_paid": order.get("amount_paid"),
                    "delivered_date": order.get("delivered_date"),
                },
            }
            self._phase = "awaiting_approval"
            self.pending_ready.set()
        self._decision_ready.wait(self.approval_timeout)
        with self._lock:
            approved = self._decision is True
            self._pending = None
            self._phase = "processing"
        return self.tools.approver(approved)(approval_request)

    def _run(self, conversation: list[dict]) -> None:
        note = "Flagged by the safety screen before interpretation"

        def interpret(messages: list[dict]) -> dict:
            nonlocal note
            if not self.live:
                note = "Interpreted by offline rules"
                return agent._rule_interpret(messages)
            try:
                result = agent._interpret(messages)
            except agent.PROVIDER_ERRORS as error:
                reason = _provider_reason(error)
                with self._lock:
                    self._provider_error = f"Live model unavailable ({reason})."
                note = f"Live model unavailable ({reason}); interpreted by offline rules"
                return agent._rule_interpret(messages)
            except ValueError:
                note = "Live model returned an unusable response"
                raise
            note = f"Interpreted by live model ({model_name()})"
            return result

        try:
            reply = agent._handle(conversation, self.tools, self._approve, interpret)
        except Exception:
            with self._lock:
                self._worker_error = True
            reply = {"reply": "The demonstration could not complete this request."}
        with self._lock:
            self._messages.append({"role": "assistant", "content": reply["reply"]})
            self._notes[len(self._messages) - 1] = note
            self._phase = "idle"
            self._pending = None
            self.finished.set()