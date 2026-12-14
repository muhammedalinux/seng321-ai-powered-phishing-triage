import React, { useState } from 'react';
import { defangUrl, extractUrlsFromText, formatTimestamp } from '../utils/sanitize';

const MAX_EML_BYTES = 5 * 1024 * 1024; // 5 MB (OpenAPI limit)

export default function ReportEmailScreen({ onSubmitReport, loading, error, reports = [], reportsLoading = false, onRefreshReports }) {
  const [mode, setMode] = useState('manual');
  const [senderAddress, setSenderAddress] = useState('');
  const [subject, setSubject] = useState('');
  const [bodyText, setBodyText] = useState('');
  const [emlFile, setEmlFile] = useState(null);
  const [validationError, setValidationError] = useState('');

  const extractedUrls = extractUrlsFromText(bodyText);

  const handleFileChange = (e) => {
    setValidationError('');
    const file = e.target.files?.[0] || null;
    if (!file) {
      setEmlFile(null);
      return;
    }
    if (!file.name.toLowerCase().endsWith('.eml')) {
      setValidationError('Only .eml files are supported (HTTP 415).');
      setEmlFile(null);
      return;
    }
    if (file.size > MAX_EML_BYTES) {
      setValidationError('File exceeds the 5 MB size limit (HTTP 413).');
      setEmlFile(null);
      return;
    }
    setEmlFile(file);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setValidationError('');

    if (mode === 'eml') {
      if (!emlFile) {
        setValidationError('Please select a valid .eml file to upload.');
        return;
      }
      await onSubmitReport({ mode: 'eml', file: emlFile });
      return;
    }

    if (!senderAddress.trim() || !subject.trim()) {
      setValidationError('Sender address and subject are required.');
      return;
    }

    await onSubmitReport({
      mode: 'manual',
      payload: {
        sender_address: senderAddress.trim(),
        subject: subject.trim(),
        body_text: bodyText.trim(),
        urls: extractedUrls,
      },
    });
  };

  return (
    <>
    <section className="panel" aria-labelledby="report-heading">
      <div className="panel-header">
        <div>
          <h2 id="report-heading">Report Suspicious Email</h2>
          <p className="muted">
            Submit suspicious email details manually or upload the original <code>.eml</code> file for advisory AI triage.
          </p>
        </div>
        <div className="segmented" role="tablist" aria-label="Submission mode">
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'manual'}
            className={mode === 'manual' ? 'seg-btn active' : 'seg-btn'}
            onClick={() => {
              setMode('manual');
              setValidationError('');
            }}
          >
            Manual Entry
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'eml'}
            className={mode === 'eml' ? 'seg-btn active' : 'seg-btn'}
            onClick={() => {
              setMode('eml');
              setValidationError('');
            }}
          >
            Upload .eml
          </button>
        </div>
      </div>

      {(validationError || error) && (
        <div className="alert alert-error" role="alert">
          {validationError || error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="form-grid" noValidate>
        {mode === 'manual' ? (
          <>
            <div className="form-field">
              <label htmlFor="sender-address">Suspicious Sender Address *</label>
              <input
                id="sender-address"
                type="email"
                placeholder="security-alert@suspicious-example.test"
                value={senderAddress}
                onChange={(e) => setSenderAddress(e.target.value)}
                required
              />
            </div>

            <div className="form-field">
              <label htmlFor="email-subject">Email Subject *</label>
              <input
                id="email-subject"
                type="text"
                placeholder="Urgent - verify your corporate account"
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                required
              />
            </div>

            <div className="form-field">
              <label htmlFor="email-body">Email Body (Plain Text — Safe Rendering)</label>
              <textarea
                id="email-body"
                rows={6}
                placeholder="Paste the email text here. Links will be defanged and never executed..."
                value={bodyText}
                onChange={(e) => setBodyText(e.target.value)}
              />
            </div>

            {extractedUrls.length > 0 && (
              <div className="info-box">
                <strong>Detected URLs (Defanged Preview):</strong>
                <ul className="url-list">
                  {extractedUrls.map((url) => (
                    <li key={url}>
                      <code>{defangUrl(url)}</code>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        ) : (
          <div className="form-field">
            <label htmlFor="eml-upload">Original Email File (.eml, max 5 MB)</label>
            <div className="dropzone">
              <input
                id="eml-upload"
                type="file"
                accept=".eml"
                onChange={handleFileChange}
              />
              <p className="muted">
                {emlFile
                  ? `Selected: ${emlFile.name} (${(emlFile.size / 1024).toFixed(1)} KB)`
                  : 'Attachments are never executed and links are never followed.'}
              </p>
            </div>
          </div>
        )}

        <div className="form-actions">
          <button type="submit" className="btn btn-primary" disabled={loading}>
            {loading ? 'Submitting & Running Analysis...' : 'Submit for Analysis'}
          </button>
        </div>
      </form>
    </section>
    <section className="panel" aria-labelledby="my-reports-heading">
      <div className="panel-header">
        <div>
          <h2 id="my-reports-heading">My Submitted Reports</h2>
          <p className="muted">Only verified reports submitted from your account are listed here.</p>
        </div>
        <button type="button" className="btn btn-secondary" onClick={onRefreshReports} disabled={reportsLoading}>
          {reportsLoading ? 'Refreshing…' : 'Refresh reports'}
        </button>
      </div>
      {reportsLoading ? (
        <div className="state-box" role="status"><div className="spinner" aria-hidden="true" /><p>Loading your reports…</p></div>
      ) : reports.length === 0 ? (
        <div className="state-box"><p><strong>No verified reports yet.</strong></p><p className="muted">Reports you submit will appear here with their current case status.</p></div>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>Report</th><th>Submitted email</th><th>Submitted</th><th>Case</th><th>Status</th></tr></thead>
            <tbody>{reports.map((report) => (
              <tr key={report.id}>
                <td><code>{report.id}</code></td>
                <td className="subject-cell">
                  <strong>{report.received_content?.subject}</strong>
                  <p><code>{report.received_content?.sender_address}</code></p>
                  <details>
                    <summary>View safe text content</summary>
                    <pre className="plain-body">{report.received_content?.body_text || 'No text body extracted.'}</pre>
                    {(report.received_content?.urls || []).length > 0 && <ul className="url-list">
                      {report.received_content.urls.map((url) => <li key={url}><code>{defangUrl(url)}</code></li>)}
                    </ul>}
                  </details>
                </td>
                <td>{formatTimestamp(report.created_at)}</td>
                <td><code>{report.case_id}</code></td>
                <td>{report.investigation_status}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
    </section>
    </>
  );
}
