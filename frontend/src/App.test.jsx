import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from './App';
import { defangUrl, extractUrlsFromText, shortId } from './utils/sanitize';

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

describe('Sanitization utilities', () => {
  it('defangs links and extracts unique URLs without opening them', () => {
    expect(defangUrl('http://verify-corp-login.xyz/auth')).toBe('hxxp://verify-corp-login[.]xyz/auth');
    expect(extractUrlsFromText('See http://one.test/a and http://one.test/a')).toEqual(['http://one.test/a']);
    expect(shortId('9c8b7a6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d')).toBe('CASE-9C8B7A6D');
  });
});

describe('server-backed workflows', () => {
  it('requires authentication and submits an Employee report to the API', async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn((url, options = {}) => {
      if (url.endsWith('/auth/login')) {
        return Promise.resolve(jsonResponse({ access_token: 'employee-token', role: 'Employee', expires_in: 3600 }));
      }
      if (url.includes('/reports') && options.method === 'POST') {
        return Promise.resolve(jsonResponse({ case_id: 'case-123', id: 'report-123' }, 201));
      }
      return Promise.resolve(jsonResponse({
        items: [{
          id: 'report-existing',
          case_id: 'case-existing',
          investigation_status: 'New',
          created_at: '2026-12-14T10:00:00Z',
          received_content: { sender_address: 'sender@example.com', subject: 'Existing report', body_text: 'Safe synthetic body', urls: [] },
        }],
        page: 1,
        page_size: 20,
        total: 1,
      }));
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<App />);

    expect(screen.queryByText(/Triage Queue/i)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText('Email'), 'employee@example.com');
    await user.type(screen.getByLabelText('Password'), 'safe-password');
    await user.click(screen.getByRole('button', { name: 'Sign In' }));
    await user.type(screen.getByLabelText(/Suspicious Sender Address/i), 'alerts@example.com');
    await user.type(screen.getByLabelText(/Email Subject/i), 'Synthetic suspicious email');
    await user.click(screen.getByRole('button', { name: /Submit for Analysis/i }));

    expect(await screen.findByText(/Report accepted and case case-123 created/)).toBeInTheDocument();
    expect(screen.getByText('My Submitted Reports')).toBeInTheDocument();
    expect(screen.getByText('Existing report')).toBeInTheDocument();
    expect(screen.getByText('Safe synthetic body')).toBeInTheDocument();
    const submitCall = fetchMock.mock.calls.find(([url, options]) => url.includes('/api/v1/reports') && options.method === 'POST');
    expect(fetchMock).toHaveBeenCalledTimes(4);
    expect(submitCall[0]).toContain('/api/v1/reports');
    expect(JSON.parse(submitCall[1].body).subject).toBe('Synthetic suspicious email');
  });

  it('loads actual analyst cases and keeps API failures visible without fake cases', async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(jsonResponse({ access_token: 'analyst-token', role: 'Analyst', expires_in: 3600 }))
      .mockResolvedValueOnce(jsonResponse({ detail: 'Database unavailable' }, 503));
    vi.stubGlobal('fetch', fetchMock);
    render(<App />);

    await user.type(screen.getByLabelText('Email'), 'analyst@example.com');
    await user.type(screen.getByLabelText('Password'), 'safe-password');
    await user.click(screen.getByRole('button', { name: 'Sign In' }));

    expect(await screen.findByText(/Database unavailable/)).toBeInTheDocument();
    expect(screen.queryByText(/CASE-00000000/i)).not.toBeInTheDocument();
    expect(fetchMock.mock.calls[1][0]).toContain('/api/v1/cases?sort=priority');
  });

  it('shows loading and empty states for a real empty analyst queue', async () => {
    const user = userEvent.setup();
    let finishCases;
    const fetchMock = vi.fn((url) => {
      if (url.endsWith('/auth/login')) {
        return Promise.resolve(jsonResponse({ access_token: 'analyst-token', role: 'Analyst', expires_in: 3600 }));
      }
      return new Promise((resolve) => { finishCases = resolve; });
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<App />);

    await user.type(screen.getByLabelText('Email'), 'analyst@example.com');
    await user.type(screen.getByLabelText('Password'), 'safe-password');
    await user.click(screen.getByRole('button', { name: 'Sign In' }));
    expect(await screen.findByText(/Loading triage queue/i)).toBeInTheDocument();
    finishCases(jsonResponse({ items: [], page: 1, page_size: 20, total: 0 }));
    expect(await screen.findByText(/No cases found/i)).toBeInTheDocument();
  });

  it('clears an expired session and asks the user to sign in again', async () => {
    localStorage.setItem('phishguard_access_token', 'expired-token');
    localStorage.setItem('phishguard_user_role', 'Analyst');
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ code: 401, message: 'Missing or invalid authentication token.' }, 401)));
    render(<App />);

    expect(await screen.findByText(/Your session expired or is invalid/i)).toBeInTheDocument();
    expect(screen.getByLabelText('Email')).toBeInTheDocument();
    expect(localStorage.getItem('phishguard_access_token')).toBeNull();
  });
});
