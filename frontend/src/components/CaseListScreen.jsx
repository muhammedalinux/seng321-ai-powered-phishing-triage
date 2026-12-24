import React from 'react';
import { formatTimestamp, shortId } from '../utils/sanitize';

function riskBadgeClass(category) {
  if (category === 'Critical') return 'badge badge-critical';
  if (category === 'Medium') return 'badge badge-medium';
  if (category === 'Low') return 'badge badge-low';
  return 'badge badge-neutral';
}

function statusBadgeClass(status) {
  if (status === 'Resolved') return 'badge badge-low';
  if (status === 'Under Review') return 'badge badge-medium';
  return 'badge badge-info';
}

export default function CaseListScreen({
  cases,
  loading,
  error,
  filters,
  onFilterChange,
  onRetry,
  onSelectCase,
  onNavigateReport,
}) {
  const totalCount = cases.length;
  const criticalCount = cases.filter(
    (c) => (c.risk_category || c.risk_assessment?.risk_category) === 'Critical'
  ).length;
  const pendingCount = cases.filter((c) => c.investigation_status !== 'Resolved').length;
  const resolvedCount = cases.filter((c) => c.investigation_status === 'Resolved').length;

  const filteredCases = cases.filter((item) => {
    const category = item.risk_category || item.risk_assessment?.risk_category || 'Unscored';
    const sender = item.report?.received_content?.sender_address || '';
    const query = filters.search.trim().toLowerCase();

    const matchesSearch =
      !query ||
      (item.subject || '').toLowerCase().includes(query) ||
      sender.toLowerCase().includes(query) ||
      shortId(item.id).toLowerCase().includes(query);

    const matchesRisk = filters.risk === 'All' || category === filters.risk;
    const matchesStatus =
      filters.status === 'All' || item.investigation_status === filters.status;

    return matchesSearch && matchesRisk && matchesStatus;
  });

  return (
    <section className="stack" aria-labelledby="cases-heading">
      <div className="kpi-grid">
        <div className="kpi-card">
          <span className="kpi-label">Total Cases</span>
          <strong className="kpi-value">{totalCount}</strong>
        </div>
        <div className="kpi-card kpi-critical">
          <span className="kpi-label">Critical Risk</span>
          <strong className="kpi-value">{criticalCount}</strong>
        </div>
        <div className="kpi-card kpi-warning">
          <span className="kpi-label">Pending Review</span>
          <strong className="kpi-value">{pendingCount}</strong>
        </div>
        <div className="kpi-card kpi-success">
          <span className="kpi-label">Resolved</span>
          <strong className="kpi-value">{resolvedCount}</strong>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 id="cases-heading">Triage Queue (Case List)</h2>
            <p className="muted">Prioritized by advisory AI risk score. Select a case to inspect indicators.</p>
          </div>
          {onNavigateReport && (
            <button type="button" className="btn btn-primary" onClick={onNavigateReport}>
              + Report Email
            </button>
          )}
        </div>

        <div className="filter-bar">
          <input
            type="search"
            aria-label="Search cases"
            placeholder="Search by subject, sender, or case ID..."
            value={filters.search}
            onChange={(e) => onFilterChange({ ...filters, search: e.target.value })}
          />
          <select
            aria-label="Filter by risk category"
            value={filters.risk}
            onChange={(e) => onFilterChange({ ...filters, risk: e.target.value })}
          >
            <option value="All">All Risks</option>
            <option value="Critical">Critical</option>
            <option value="Medium">Medium</option>
            <option value="Low">Low</option>
          </select>
          <select
            aria-label="Filter by investigation status"
            value={filters.status}
            onChange={(e) => onFilterChange({ ...filters, status: e.target.value })}
          >
            <option value="All">All Statuses</option>
            <option value="New">New</option>
            <option value="Under Review">Under Review</option>
            <option value="Resolved">Resolved</option>
          </select>
        </div>

        {loading ? (
          <div className="state-box" role="status" aria-live="polite">
            <div className="spinner" aria-hidden="true" />
            <p>Loading triage queue...</p>
          </div>
        ) : error ? (
          <div className="state-box state-error" role="alert">
            <p><strong>Failed to load cases:</strong> {error}</p>
            <button type="button" className="btn btn-secondary" onClick={onRetry}>
              Retry
            </button>
          </div>
        ) : filteredCases.length === 0 ? (
          <div className="state-box">
            <p><strong>No cases found.</strong></p>
            <p className="muted">Try clearing your filters or submit a new suspicious email report.</p>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => onFilterChange({ search: '', risk: 'All', status: 'All' })}
            >
              Reset Filters
            </button>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Case ID</th>
                  <th>Subject</th>
                  <th>Advisory Risk</th>
                  <th>Analysis</th>
                  <th>Investigation</th>
                  <th>Created</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {filteredCases.map((item) => {
                  const category = item.risk_category ?? item.risk_assessment?.risk_category ?? null;
                  const score = item.score ?? item.risk_assessment?.score ?? null;
                  const analysisStatus =
                    item.analysis_status ?? item.risk_assessment?.analysis_status ?? 'Pending';

                  return (
                    <tr key={item.id}>
                      <td><code>{shortId(item.id)}</code></td>
                      <td className="subject-cell">{item.subject}</td>
                      <td>
                        <span className={riskBadgeClass(category)}>
                          {category ? `${category} (${score ?? '—'})` : 'Unscored'}
                        </span>
                      </td>
                      <td>{analysisStatus}</td>
                      <td>
                        <span className={statusBadgeClass(item.investigation_status)}>
                          {item.investigation_status}
                        </span>
                      </td>
                      <td>{formatTimestamp(item.created_at)}</td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-sm btn-secondary"
                          onClick={() => onSelectCase(item.id)}
                        >
                          Inspect
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
