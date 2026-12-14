import React, { useEffect, useState } from 'react';
import { apiClient, clearAuthSession, getAuthToken, setAuthSession } from './api/client';
import { INITIAL_MOCK_CASES } from './api/mockData';
import ReportEmailScreen from './components/ReportEmailScreen';
import CaseListScreen from './components/CaseListScreen';
import CaseDetailScreen from './components/CaseDetailScreen';
import AnalystReviewScreen from './components/AnalystReviewScreen';

function buildLocalRiskAssessment(subject = '', body = '', urls = []) {
  const text = `${subject} ${body}`.toLowerCase();
  const evidence = [];
  let score = 15;

  if (/urgent|suspend|verify|password|immediately|24 hours|locked/.test(text)) {
    score += 35;
    evidence.push('Urgency or credential-harvesting language detected');
  }
  if (/invoice|wire|bank|payment|billing/.test(text)) {
    score += 20;
    evidence.push('Financial or billing keywords detected');
  }
  if (urls.length > 0) {
    score += 25;
    evidence.push(`Contains ${urls.length} external link(s) requiring verification`);
  }

  score = Math.min(score, 98);
  const risk_category = score >= 75 ? 'Critical' : score >= 40 ? 'Medium' : 'Low';
  if (evidence.length === 0) {
    evidence.push('No high-risk phishing heuristics triggered');
  }

  return {
    analysis_status: 'Completed',
    risk_category,
    score,
    evidence,
    model_version: 'rules-1.0',
    failure_reason: null,
    completed_at: new Date().toISOString(),
  };
}

export default function App() {
  const [dataMode, setDataMode] = useState(getAuthToken() ? 'live' : 'demo');
  const [activeView, setActiveView] = useState('cases');
  const [cases, setCases] = useState(INITIAL_MOCK_CASES);
  const [selectedCaseId, setSelectedCaseId] = useState(INITIAL_MOCK_CASES[0].id);
  const [selectedCaseDetail, setSelectedCaseDetail] = useState(INITIAL_MOCK_CASES[0]);
  const [filters, setFilters] = useState({ search: '', risk: 'All', status: 'All' });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [bannerMessage, setBannerMessage] = useState('');

  // Login modal state for Live API mode
  const [showLogin, setShowLogin] = useState(false);
  const [loginEmail, setLoginEmail] = useState('analyst@example.test');
  const [loginPassword, setLoginPassword] = useState('');
  const [isAuthenticated, setIsAuthenticated] = useState(Boolean(getAuthToken()));

  const loadLiveCases = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await apiClient.listCases({ sort: 'priority' });
      const items = data.items || [];
      setCases(items);
    } catch (err) {
      setError(err.message || 'Could not reach backend API.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (dataMode === 'live') {
      loadLiveCases();
    } else {
      setError('');
    }
  }, [dataMode]);

  const currentCase =
    dataMode === 'live'
      ? selectedCaseDetail
      : cases.find((c) => c.id === selectedCaseId) || cases[0] || null;

  const handleSelectCase = async (caseId) => {
    setSelectedCaseId(caseId);
    setActiveView('detail');
    setError('');
    setBannerMessage('');

    if (dataMode === 'live') {
      setLoading(true);
      try {
        const [detail, history] = await Promise.all([
          apiClient.getCase(caseId),
          apiClient.listCaseHistory(caseId).catch(() => []),
        ]);
        setSelectedCaseDetail({ ...detail, history });
      } catch (err) {
        setError(err.message || 'Failed to load case details.');
      } finally {
        setLoading(false);
      }
    }
  };

  const handleSubmitReport = async ({ mode, payload, file }) => {
    setLoading(true);
    setError('');
    setBannerMessage('');

    if (dataMode === 'live') {
      try {
        if (mode === 'eml') {
          await apiClient.createReportEml(file);
        } else {
          await apiClient.createReportJson(payload);
        }
        await loadLiveCases();
        setBannerMessage('Report submitted and linked case created.');
        setActiveView('cases');
      } catch (err) {
        setError(err.message || 'Failed to submit report.');
      } finally {
        setLoading(false);
      }
      return;
    }

    // Demo mode: create OpenAPI-compliant report + case locally
    const now = new Date().toISOString();
    const newCaseId = `case-${Date.now()}`;
    const newReportId = `rep-${Date.now()}`;
    const subject =
      mode === 'eml' ? `[EML Upload] ${file.name}` : payload.subject;
    const sender =
      mode === 'eml' ? 'extracted-from-eml@suspicious.test' : payload.sender_address;
    const bodyText =
      mode === 'eml'
        ? `Parsed plain-text content from ${file.name}. Attachments were not executed.`
        : payload.body_text;
    const urls = mode === 'eml' ? [] : payload.urls || [];

    const assessment = buildLocalRiskAssessment(subject, bodyText, urls);

    const newCase = {
      id: newCaseId,
      report_id: newReportId,
      subject,
      investigation_status: 'New',
      final_classification: null,
      assignee_id: null,
      created_at: now,
      updated_at: now,
      report: {
        id: newReportId,
        source_channel: 'Manual',
        submitter_id: '7a1c9d2e-3b4f-4e5a-8c6d-0f1e2d3c4b5a',
        submitter_attribution_status: 'Verified',
        received_content: {
          sender_address: sender,
          subject,
          body_text: bodyText,
          urls,
        },
        safe_metadata: { spf: 'NONE', dkim: 'NONE', dmarc: 'NONE' },
        case_id: newCaseId,
        investigation_status: 'New',
        created_at: now,
      },
      risk_assessment: assessment,
      history: [
        {
          id: `hist-${Date.now()}-1`,
          case_id: newCaseId,
          actor_id: '7a1c9d2e-3b4f-4e5a-8c6d-0f1e2d3c4b5a',
          action_type: 'ReportCreated',
          note_text: null,
          old_value: null,
          new_value: 'New',
          timestamp: now,
        },
        {
          id: `hist-${Date.now()}-2`,
          case_id: newCaseId,
          actor_id: null,
          action_type: 'AnalysisCompleted',
          note_text: null,
          old_value: 'Pending',
          new_value: `${assessment.risk_category} (${assessment.score})`,
          timestamp: now,
        },
      ],
    };

    setCases((prev) => [newCase, ...prev]);
    setSelectedCaseId(newCaseId);
    setBannerMessage('Report submitted and analyzed.');
    setActiveView('cases');
    setLoading(false);
  };

  const handleStartReview = async (caseId) => {
    setError('');
    setActiveView('review');

    // OpenAPI rule: New -> Under Review before Resolved
    if (dataMode === 'live' && selectedCaseDetail?.investigation_status === 'New') {
      try {
        const updated = await apiClient.updateCase(caseId, {
          investigation_status: 'Under Review',
        });
        setSelectedCaseDetail((prev) => ({ ...prev, ...updated }));
      } catch {
        // allow screen to open even if already transitioned
      }
    }
  };

  const handleSubmitVerdict = async ({
    caseId,
    investigation_status,
    final_classification,
    note_text,
  }) => {
    setLoading(true);
    setError('');

    if (dataMode === 'live') {
      try {
        if (
          selectedCaseDetail?.investigation_status === 'New' &&
          investigation_status === 'Resolved'
        ) {
          await apiClient.updateCase(caseId, { investigation_status: 'Under Review' });
        }
        await apiClient.updateCase(caseId, {
          investigation_status,
          final_classification,
        });
        if (note_text) {
          await apiClient.addCaseNote(caseId, note_text);
        }
        await loadLiveCases();
        setBannerMessage(`Verdict saved: ${final_classification} (${investigation_status}).`);
        setActiveView('cases');
      } catch (err) {
        setError(err.message || 'Failed to save verdict.');
      } finally {
        setLoading(false);
      }
      return;
    }

    const now = new Date().toISOString();
    setCases((prev) =>
      prev.map((item) => {
        if (item.id !== caseId) return item;
        const extraHistory = [
          {
            id: `hist-${Date.now()}-v`,
            case_id: caseId,
            actor_id: 'analyst-local',
            action_type: 'ClassificationSet',
            note_text: null,
            old_value: item.final_classification,
            new_value: final_classification,
            timestamp: now,
          },
        ];
        if (note_text) {
          extraHistory.push({
            id: `hist-${Date.now()}-n`,
            case_id: caseId,
            actor_id: 'analyst-local',
            action_type: 'NoteAdded',
            note_text,
            old_value: null,
            new_value: null,
            timestamp: now,
          });
        }
        return {
          ...item,
          investigation_status,
          final_classification,
          updated_at: now,
          history: [...(item.history || []), ...extraHistory],
        };
      })
    );
    setBannerMessage(`Verdict saved: ${final_classification} (${investigation_status}).`);
    setActiveView('cases');
    setLoading(false);
  };

  const handleAddNote = async (caseId, noteText) => {
    setLoading(true);
    setError('');

    if (dataMode === 'live') {
      try {
        const entry = await apiClient.addCaseNote(caseId, noteText);
        setSelectedCaseDetail((prev) => ({
          ...prev,
          history: [...(prev?.history || []), entry],
        }));
      } catch (err) {
        setError(err.message || 'Failed to add note.');
      } finally {
        setLoading(false);
      }
      return;
    }

    const entry = {
      id: `hist-${Date.now()}`,
      case_id: caseId,
      actor_id: 'analyst-local',
      action_type: 'NoteAdded',
      note_text: noteText,
      old_value: null,
      new_value: null,
      timestamp: new Date().toISOString(),
    };
    setCases((prev) =>
      prev.map((item) =>
        item.id === caseId ? { ...item, history: [...(item.history || []), entry] } : item
      )
    );
    setLoading(false);
  };

  const handleRetryAnalysis = async (reportId) => {
    if (dataMode !== 'live') return;
    setLoading(true);
    setError('');
    try {
      await apiClient.retryReportAnalysis(reportId);
      setBannerMessage('Risk analysis retry started.');
      await handleSelectCase(selectedCaseId);
    } catch (err) {
      setError(err.message || 'Failed to retry analysis.');
    } finally {
      setLoading(false);
    }
  };

  const handleLogin = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      const res = await apiClient.login(loginEmail, loginPassword);
      setAuthSession(res.access_token, res.role);
      setIsAuthenticated(true);
      setShowLogin(false);
      setDataMode('live');
      setBannerMessage(`Signed in as ${res.role}.`);
    } catch (err) {
      setError(err.message || 'Invalid credentials.');
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = () => {
    clearAuthSession();
    setIsAuthenticated(false);
    setDataMode('demo');
    setBannerMessage('Switched back to Demo Mode.');
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-dot" aria-hidden="true" />
          <div>
            <h1>PhishGuard AI</h1>
            <span className="brand-sub">Phishing Triage System</span>
          </div>
        </div>

        <nav className="nav-links" aria-label="Main navigation">
          <button
            type="button"
            className={activeView === 'cases' ? 'nav-btn active' : 'nav-btn'}
            onClick={() => {
              setActiveView('cases');
              setError('');
            }}
          >
            Case Queue
          </button>
          <button
            type="button"
            className={activeView === 'report' ? 'nav-btn active' : 'nav-btn'}
            onClick={() => {
              setActiveView('report');
              setError('');
            }}
          >
            Report Email
          </button>
        </nav>

        <div className="mode-controls">
          <button
            type="button"
            className="btn btn-sm btn-secondary"
            onClick={() => setDataMode((m) => (m === 'demo' ? 'live' : 'demo'))}
            title="Toggle between local demo data and Live Backend API"
          >
            Mode: {dataMode === 'demo' ? 'Demo' : 'Live API'}
          </button>
          {isAuthenticated ? (
            <button type="button" className="btn btn-sm btn-secondary" onClick={handleLogout}>
              Sign Out
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-sm btn-primary"
              onClick={() => setShowLogin((s) => !s)}
            >
              API Sign In
            </button>
          )}
        </div>
      </header>

      <main className="main-container">
        {showLogin && (
          <section className="panel login-panel" aria-label="API Sign In">
            <h3>Sign In to Backend API</h3>
            <form onSubmit={handleLogin} className="login-form">
              <input
                type="email"
                placeholder="analyst@example.test"
                value={loginEmail}
                onChange={(e) => setLoginEmail(e.target.value)}
                required
              />
              <input
                type="password"
                placeholder="Password"
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
                required
              />
              <button type="submit" className="btn btn-primary" disabled={loading}>
                {loading ? 'Signing in...' : 'Sign In'}
              </button>
            </form>
          </section>
        )}

        {bannerMessage && (
          <div className="alert alert-success" role="status">
            <span>{bannerMessage}</span>
            <button
              type="button"
              className="close-btn"
              onClick={() => setBannerMessage('')}
              aria-label="Dismiss message"
            >
              ×
            </button>
          </div>
        )}

        {activeView === 'report' && (
          <ReportEmailScreen
            onSubmitReport={handleSubmitReport}
            loading={loading}
            error={error}
          />
        )}

        {activeView === 'cases' && (
          <CaseListScreen
            cases={cases}
            loading={loading}
            error={error}
            filters={filters}
            onFilterChange={setFilters}
            onRetry={loadLiveCases}
            onSelectCase={handleSelectCase}
            onNavigateReport={() => setActiveView('report')}
          />
        )}

        {activeView === 'detail' && (
          <CaseDetailScreen
            caseItem={currentCase}
            loading={loading}
            error={error}
            onBack={() => setActiveView('cases')}
            onStartReview={handleStartReview}
            onRetryAnalysis={handleRetryAnalysis}
          />
        )}

        {activeView === 'review' && (
          <AnalystReviewScreen
            caseItem={currentCase}
            loading={loading}
            error={error}
            onBack={() => setActiveView('detail')}
            onSubmitVerdict={handleSubmitVerdict}
            onAddNote={handleAddNote}
          />
        )}
      </main>
    </div>
  );
}