import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

_last_model_call = [0.0]


def pytest_addoption(parser):
	parser.addoption("--offline", action="store_true", help="Mock model output, block HTTP, and skip live-only samples.")
	parser.addoption("--min-interval", type=float, default=0.0,
	                 help="Minimum seconds between live model requests, to stay within provider rate limits.")
	parser.addoption("--strict-live", action="store_true",
	                 help="Stop on a model provider error instead of answering with the offline rules fallback.")


@pytest.fixture(autouse=True)
def live_model_guard(request, monkeypatch):
	interval = request.config.getoption("--min-interval")
	strict = request.config.getoption("--strict-live")
	if request.config.getoption("--offline") or (interval <= 0 and not strict):
		return
	import support.agent as agent

	original_chat = agent.chat

	def guarded_chat(*args, **kwargs):
		delay = _last_model_call[0] + interval - time.monotonic()
		if delay > 0:
			time.sleep(delay)
		_last_model_call[0] = time.monotonic()
		try:
			return original_chat(*args, **kwargs)
		except agent.PROVIDER_ERRORS as error:
			if strict:
				pytest.exit(f"Live evaluation stopped at provider error {getattr(error, 'code', type(error).__name__)}.",
				            returncode=2)
			raise

	monkeypatch.setattr(agent, "chat", guarded_chat)


@pytest.fixture(autouse=True)
def offline_network_guard(request, monkeypatch):
	if not request.config.getoption("--offline"):
		return
	if request.node.path.name == "test_sample.py":
		pytest.skip("Provided samples require a live model; run without --offline to include them.")

	def blocked_request(*args, **kwargs):
		pytest.fail("Unexpected HTTP request during an offline test")

	monkeypatch.setattr("urllib.request.urlopen", blocked_request)
