import React from 'react';
import { defangUrl, formatTimestamp, shortId } from '../utils/sanitize';

function scoreTierClass(category) {
  if (category === 'Critical') return 'score-banner score-critical';
  if (category === 'Medium') return 'score-banner score-medium';
  if (category === 'Low') return 'score-banner score-low';
  return 'score-banner score-neutral';
}

export default function CaseDetailScreen({
  caseItem,
  loading,
  error,
  onBack,
  onStartReview,
  onRetryAnalysis,
  onRefresh,
}) {
  if (loading) {
    return (
      <section className="panel state-box" role="status">
        <div className="spinner" aria-hidden="true" />
        <p>Loading case details and AI risk assessment...</p>
      </section>
    );
  }

  if (error) {
    return (
      <section className="panel state-box state-error" role="alert">
        <p><strong>Unable to load case details:</strong> {error}</p>
        <button type="button" className="btn btn-secondary" onClick={onBack}>
          Back to Case List
        </button>
      </section>
    );
  }

  if (!caseItem) {
    return (
      <section className="panel state-box">
        <p><strong>No case selected.</strong></p>
        <button type="button" className="btn btn-secondary" onClick={onBack}>
          Back to Case List
        </button>
      </section>
    );
  }

  const content = caseItem.report?.received_content || {};
  const meta = caseItem.report?.safe_metadata || {};
  const assessment = caseItem.risk_assessment || { analysis_status: 'Pending', evidence: [] };
  const urls = content.urls || [];

  return (
    <section className="stack" aria-labelledby="detail-heading">
      <div className="toolbar">
        <button type="button" className="btn btn-secondary" onClick={onBack}>
          ← Back to Queue
        </button>
        <button type="button" className="btn btn-secondary" onClick={onRefresh} disabled={loading}>
          Refresh assessment
        </button>
        <button type="button" className="btn btn-primary" onClick={() => onStartReview(caseItem.id)}>
          {caseItem.investigation_status === 'Resolved'
            ? 'View Analyst Verdict'
            : 'Start Analyst Review'}
        </button>
      </div>

      <div className="detail-grid">
        <div className="panel">
          <div className="panel-header">
            <div>
              <span className="eyebrow">{shortId(caseItem.id)}</span>
              <h2 id="detail-heading">{content.subject || caseItem.subject}</h2>
            </div>
            <span className="badge badge-info">{caseItem.investigation_status}</span>
          </div>

          <dl className="meta-list">
            <div>
              <dt>Sender</dt>
              <dd><code>{content.sender_address || 'Unknown'}</code></dd>
            </div>
            <div>
              <dt>Channel</dt>
              <dd>{caseItem.report?.source_channel || 'Manual'} ({caseItem.report?.submitter_attribution_status || 'Verified'})</dd>
            </div>
            <div>
              <dt>Reported At</dt>
              <dd>{formatTimestamp(caseItem.created_at)}</dd>
            </div>
          </dl>

          <div className="auth-checks" aria-label="Header authentication checks">
            <span className="chip">SPF: <strong>{meta.spf || 'N/A'}</strong></span>
            <span className="chip">DKIM: <strong>{meta.dkim || 'N/A'}</strong></span>
            <span className="chip">DMARC: <strong>{meta.dmarc || 'N/A'}</strong></span>
          </div>

          <h3>Sanitized Email Body (Plain Text)</h3>
          <pre className="plain-body">
            {content.body_text || 'No text body extracted.'}
          </pre>

          <h3>Extracted URLs (Defanged)</h3>
          {urls.length === 0 ? (
            <p className="muted">No URLs found in this email.</p>
          ) : (
            <ul className="url-list">
              {urls.map((url) => (
                <li key={url}>
                  <code>{defangUrl(url)}</code>
                </li>
              ))}
            </ul>
          )}
        </div>

        <aside className="panel" aria-label="Advisory AI risk assessment">
          <h3>Advisory AI Risk Assessment</h3>
          <p className="muted">
            Advisory only — final classification is always decided by the SOC analyst.
          </p>

          <div className={scoreTierClass(assessment.risk_category)}>
            <span className="score-number">
              {assessment.score !== null && assessment.score !== undefined
                ? `${assessment.score}/100`
                : '—/100'}
            </span>
            <div>
              <strong>{assessment.risk_category || 'Unscored'}</strong>
              <div className="muted">Status: {assessment.analysis_status}</div>
            </div>
          </div>

          {assessment.analysis_status === 'Failed' && (
            <div className="alert alert-error">
              <p>Analysis failed: {assessment.failure_reason || 'Timeout or parser error.'}</p>
              <button
                type="button"
                className="btn btn-sm btn-secondary"
                onClick={() => onRetryAnalysis(caseItem.report_id)}
              >
                Retry Analysis
              </button>
            </div>
          )}

          <h4>Phishing Indicators (Evidence)</h4>
          {assessment.evidence && assessment.evidence.length > 0 ? (
            <ul className="indicator-list">
              {assessment.evidence.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          ) : (
            <p className="muted">No risk indicators available yet.</p>
          )}

          {caseItem.final_classification && (
            <div className="info-box">
              <strong>Recorded Final Verdict:</strong> {caseItem.final_classification}
            </div>
          )}
        </aside>
      </div>
    </section>
  );
}
