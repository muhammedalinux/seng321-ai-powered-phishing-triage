"""Settings and fixtures for the browser end-to-end tests (issue #69).

The tests drive the real application started with ``docker compose up --build``:
the React frontend in Chromium, the FastAPI backend, the analysis worker and
PostgreSQL. Nothing is mocked. Accounts are created with ``e2e/seed_users.sh``.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from helpers import ANALYST, API_URL, BASE_URL, EMPLOYEE, Account

SCREENSHOT_DIR = Path(os.getenv("E2E_SCREENSHOT_DIR", "test-results/screenshots"))

# Analysis runs in the background; give the UI time to show the finished result.
expect.set_options(timeout=20_000)


def _get(url: str) -> int:
    with urllib.request.urlopen(url, timeout=10) as response:
        return response.status


def _login_status(account: Account) -> int:
    request = urllib.request.Request(
        f"{API_URL}/api/v1/auth/login",
        data=json.dumps({"email": account.email, "password": account.password}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


@pytest.fixture(scope="session", autouse=True)
def running_application() -> None:
    """Stop early with a clear message if the stack or the test accounts are missing."""
    for url in (f"{API_URL}/health", BASE_URL):
        try:
            _get(url)
        except Exception as error:  # noqa: BLE001 - any failure means the stack is not ready
            pytest.exit(f"{url} is not reachable ({error}). Start the app with 'docker compose up --build'.", returncode=3)
    for account in (EMPLOYEE, ANALYST):
        if _login_status(account) != 200:
            pytest.exit(f"Cannot sign in as {account.email}. Create the accounts with 'bash e2e/seed_users.sh'.", returncode=3)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)


@pytest.fixture()
def run_id() -> str:
    """Unique tag so each run finds its own report among older data."""
    return uuid.uuid4().hex[:8]


@pytest.fixture()
def shot(request):
    """Save a named full-page screenshot as evidence for the test report."""

    def _shot(page: Page, name: str) -> None:
        page.screenshot(path=str(SCREENSHOT_DIR / f"{request.node.name}-{name}.png"), full_page=True)

    return _shot
