import React from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import App from './App';
import { defangUrl, extractUrlsFromText, shortId } from './utils/sanitize';

describe('Sanitization utilities', () => {
  it('defangs http and https URLs safely', () => {
    expect(defangUrl('http://verify-corp-login.xyz/auth')).toBe(
      'hxxp://verify-corp-login[.]xyz/auth'
    );
    expect(defangUrl('https://example.test/login')).toBe(
      'hxxps://example[.]test/login'
    );
  });

  it('extracts unique URLs from email body text', () => {
    const urls = extractUrlsFromText(
      'Visit http://evil.test/a and http://evil.test/a or https://ok.test/b'
    );
    expect(urls).toEqual(['http://evil.test/a', 'https://ok.test/b']);
  });

  it('formats long UUIDs into short CASE IDs', () => {
    expect(shortId('9c8b7a6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d')).toBe('CASE-9C8B7A6D');
  });
});

describe('PhishGuard AI MVP workflow', () => {
  it('renders the triage queue and allows inspecting a case with defanged URLs', async () => {
    const user = userEvent.setup();
    render(<App />);

    expect(screen.getByText(/Triage Queue/i)).toBeInTheDocument();
    expect(screen.getByText(/Critical \(92\)/i)).toBeInTheDocument();

    const inspectButtons = screen.getAllByRole('button', { name: /Inspect/i });
    await user.click(inspectButtons[0]);

    expect(screen.getByText(/Advisory AI Risk Assessment/i)).toBeInTheDocument();
    expect(screen.getByText('92/100')).toBeInTheDocument();
    expect(screen.getByText('hxxp://verify-corp-login[.]xyz/auth')).toBeInTheDocument();
  });

  it('submits a new suspicious email report and adds it to the queue', async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole('button', { name: /^Report Email$/i }));
    await user.type(
      screen.getByLabelText(/Suspicious Sender Address/i),
      'alerts@fake-bank.test'
    );
    await user.type(
      screen.getByLabelText(/Email Subject/i),
      'Urgent password reset required'
    );
    await user.type(
      screen.getByLabelText(/Email Body/i),
      'Click http://fake-bank.test/reset immediately.'
    );

    await user.click(screen.getByRole('button', { name: /Submit for Analysis/i }));

    expect(screen.getByText(/Report submitted and analyzed/i)).toBeInTheDocument();
    expect(screen.getByText('Urgent password reset required')).toBeInTheDocument();
  });

  it('completes analyst review and records a final verdict', async () => {
    const user = userEvent.setup();
    render(<App />);

    const inspectButtons = screen.getAllByRole('button', { name: /Inspect/i });
    await user.click(inspectButtons[0]);
    await user.click(screen.getByRole('button', { name: /Start Analyst Review/i }));

    await user.type(
      screen.getByLabelText(/Investigation Notes/i),
      'Confirmed spoofed domain with IT security.'
    );
    await user.click(screen.getByRole('button', { name: /Confirm & Submit Verdict/i }));

    expect(screen.getByText(/Verdict saved: Phishing/i)).toBeInTheDocument();
  });

  it('shows empty state when search filter matches no cases', async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.type(screen.getByLabelText(/Search cases/i), 'nonexistent-xyz-999');
    expect(screen.getByText(/No cases found/i)).toBeInTheDocument();
  });
});