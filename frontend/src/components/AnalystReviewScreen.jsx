import React, { useState } from 'react';
import { formatTimestamp, shortId } from '../utils/sanitize';

const CLASSIFICATIONS = ['Phishing', 'Legitimate', 'Inconclusive'];

export default function AnalystReviewScreen({
  caseItem,
  loading,
  error,
  onBack,
  onSubmitVerdict,
  onAddNote,
}) {
  const [classification, setClassification] = useState(
    caseItem?.final_classification || 'Phishing'
  );
  const [targetStatus, setTargetStatus] = useState(
    caseItem?.investigation_status === 'Resolved' ? 'Resolved' : 'Resolved'
  );
  const [noteText, setNoteText] = useState('');
  const [validationError, setValidationError] = useState('');

  if (!caseItem) {
    return (
      <section className="panel state-box">
        <p>No case selected for review.</p>
        <button type="button" className="btn btn-secondary" onClick={onBack}>
          Back to Case List
        </button>
      </section>
    );
  }

  const handleVerdictSubmit = async (e) => {
    e.preventDefault();
    setValidationError('');

    if (targetStatus === 'Resolved' && !classification) {
      setValidationError('Final classification is required to resolve a case.');
      return;
    }

    await onSubmitVerdict({
      caseId: caseItem.id,
      investigation_status: targetStatus,
      final_classification: classification,
      note_text: noteText.trim(),
    });
    setNoteText('');
  };

  const handleNoteOnly = async () => {
    if (!noteText.trim()) {
      setValidationError('Please enter a note before adding.');
      return;
    }
    setValidationError('');
    await onAddNote(caseItem.id, noteText.trim());
    setNoteText('');
  };

  return (
    <section className="stack" aria-labelledby="review-heading">
      <div className="toolbar">
        <button type="button" className="btn btn-secondary" onClick={onBack}>
          ← Back to Case Details
        </button>
      </div>

      <div className="detail-grid">
        <div className="panel">
          <span className="eyebrow">{shortId(caseItem.id)}</span>
          <h2 id="review-heading">Analyst Review & Final Verdict</h2>
          <p className="muted">
            Subject: <strong>{caseItem.report?.received_content?.subject || caseItem.subject}</strong> — Advisory AI Score:{' '}
            <strong>
              {caseItem.risk_assessment?.score ?? '—'}/100 ({caseItem.risk_assessment?.risk_category || 'Unscored'})
            </strong>
          </p>

          {(validationError || error) && (
            <div className="alert alert-error" role="alert">
              {validationError || error}
            </div>
          )}

          <form onSubmit={handleVerdictSubmit} className="form-grid">
            <fieldset className="verdict-group">
              <legend>Final Classification *</legend>
              <div className="verdict-options">
                {CLASSIFICATIONS.map((option) => (
                  <label
                    key={option}
                    className={
                      classification === option ? 'verdict-card selected' : 'verdict-card'
                    }
                  >
                    <input
                      type="radio"
                      name="final_classification"
                      value={option}
                      checked={classification === option}
                      onChange={() => setClassification(option)}
                    />
                    <span>{option}</span>
                  </label>
                ))}
              </div>
            </fieldset>

            <div className="form-field">
              <label htmlFor="investigation-status">Investigation Status</label>
              <select
                id="investigation-status"
                value={targetStatus}
                onChange={(e) => setTargetStatus(e.target.value)}
              >
                <option value="Under Review">Under Review</option>
                <option value="Resolved">Resolved (Close Case)</option>
              </select>
            </div>

            <div className="form-field">
              <label htmlFor="analyst-note">Investigation Notes</label>
              <textarea
                id="analyst-note"
                rows={4}
                placeholder="Document domain checks, header findings, or remediation steps..."
                value={noteText}
                onChange={(e) => setNoteText(e.target.value)}
              />
            </div>

            <div className="form-actions">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleNoteOnly}
                disabled={loading}
              >
                Add Note Only
              </button>
              <button type="submit" className="btn btn-primary" disabled={loading}>
                {loading ? 'Saving Verdict...' : 'Confirm & Submit Verdict'}
              </button>
            </div>
          </form>
        </div>

        <aside className="panel" aria-label="Case audit trail">
          <h3>Case History & Audit Trail</h3>
          {caseItem.history && caseItem.history.length > 0 ? (
            <ol className="history-list">
              {caseItem.history.map((entry) => (
                <li key={entry.id} className="history-item">
                  <div className="history-head">
                    <strong>{entry.action_type}</strong>
                    <span className="muted">{formatTimestamp(entry.timestamp)}</span>
                  </div>
                  {entry.new_value && (
                    <p className="muted">
                      {entry.old_value ? `${entry.old_value} → ` : ''}
                      {entry.new_value}
                    </p>
                  )}
                  {entry.note_text && <p className="note-quote">{entry.note_text}</p>}
                </li>
              ))}
            </ol>
          ) : (
            <p className="muted">No history entries recorded yet.</p>
          )}
        </aside>
      </div>
    </section>
  );
}
