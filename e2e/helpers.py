"""Accounts and sign-in steps shared by the E2E tests."""

from __future__ import annotations

import os
from dataclasses import dataclass

from playwright.sync_api import Page, expect

BASE_URL = os.getenv("E2E_BASE_URL", "http://localhost:5173").rstrip("/")
API_URL = os.getenv("E2E_API_URL", "http://localhost:8000").rstrip("/")


@dataclass(frozen=True)
class Account:
    email: str
    password: str
    role: str


EMPLOYEE = Account(
    os.getenv("E2E_EMPLOYEE_EMAIL", "e2e.employee@example.com"),
    os.getenv("E2E_EMPLOYEE_PASSWORD", "e2e-employee-password-1"),
    "Employee",
)
ANALYST = Account(
    os.getenv("E2E_ANALYST_EMAIL", "e2e.analyst@example.com"),
    os.getenv("E2E_ANALYST_PASSWORD", "e2e-analyst-password-1"),
    "Analyst",
)


def sign_in(page: Page, account: Account) -> None:
    page.goto(BASE_URL)
    page.get_by_label("Email", exact=True).fill(account.email)
    page.get_by_label("Password", exact=True).fill(account.password)
    page.get_by_role("button", name="Sign In").click()
    expect(page.get_by_text(f"Signed in as {account.role}.")).to_be_visible()


def sign_out(page: Page) -> None:
    page.get_by_role("button", name="Sign Out").click()
    expect(page.get_by_role("heading", name="Sign in to PhishGuard AI")).to_be_visible()
