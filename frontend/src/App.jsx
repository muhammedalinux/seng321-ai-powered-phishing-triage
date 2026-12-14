import React, { useCallback, useEffect, useState } from 'react';
import { apiClient, clearAuthSession, getAuthToken, getStoredRole, setAuthSession } from './api/client';
import ReportEmailScreen from './components/ReportEmailScreen';
import CaseListScreen from './components/CaseListScreen';
import CaseDetailScreen from './components/CaseDetailScreen';
import AnalystReviewScreen from './components/AnalystReviewScreen';

const wait = (ms) => new Promise((resolve) => window.setTimeout(resolve, ms));

export default function App() {
  const [role, setRole] = useState(getAuthToken() ? getStoredRole() : '');
  const [activeView, setActiveView] = useState(getAuthToken() && getStoredRole() === 'Analyst' ? 'cases' : 'report');
  const [cases, setCases] = useState([]);
  const [reports, setReports] = useState([]);
  const [reportsLoading, setReportsLoading] = useState(false);
  const [selectedCaseId, setSelectedCaseId] = useState('');
  const [selectedCaseDetail, setSelectedCaseDetail] = useState(null);
  const [filters, setFilters] = useState({ search: '', risk: 'All', status: 'All' });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [bannerMessage, setBannerMessage] = useState('');
  const [loginEmail, setLoginEmail] = useState('');
  const [loginPassword, setLoginPassword] = useState('');

  const handleApiError = useCallback((err) => {
    if (err.status === 401 && getAuthToken()) {
      clearAuthSession();
      setRole('');
      setSelectedCaseDetail(null);
      setCases([]);
      setReports([]);
      setError('Your session expired or is invalid. Sign in again to continue.');
      return;
    }
    setError(err.message || 'Could not reach the backend API. Check the service and try again.');
  }, []);

  const loadLiveCases = useCallback(async () => {
    if (role !== 'Analyst' || !getAuthToken()) return;
    setLoading(true);
    setError('');
    try {
      const data = await apiClient.listCases({ sort: 'priority' });
      setCases(data.items || []);
    } catch (err) {
      handleApiError(err);
    } finally {
      setLoading(false);
    }
  }, [handleApiError, role]);

  const loadEmployeeReports = useCallback(async () => {
    if (role !== 'Employee' || !getAuthToken()) return;
    setReportsLoading(true);
    setError('');
    try {
      const result = await apiClient.listReports({ page: 1, page_size: 20 });
      setReports(result.items || []);
    } catch (err) {
      handleApiError(err);
    } finally {
      setReportsLoading(false);
    }
  }, [handleApiError, role]);

  useEffect(() => {
    if (role === 'Analyst') loadLiveCases();
    if (role === 'Employee') loadEmployeeReports();
  }, [loadEmployeeReports, loadLiveCases, role]);

  const currentCase = selectedCaseDetail;

  const handleSelectCase = async (caseId) => {
    setSelectedCaseId(caseId);
    setSelectedCaseDetail(null);
    setActiveView('detail');
    setLoading(true);
    setError('');
    try {
      let detail;
      // Analysis runs asynchronously. Refresh a bounded number of times, then leave
      // the real Pending state visible for a later manual refresh.
      for (let attempt = 0; attempt < 8; attempt += 1) {
        detail = await apiClient.getCase(caseId);
        if (detail.risk_assessment?.analysis_status !== 'Pending') break;
        if (attempt < 7) await wait(1250);
      }
      const history = await apiClient.listCaseHistory(caseId);
      setSelectedCaseDetail({ ...detail, history });
    } catch (err) {
      handleApiError(err);
    } finally {
      setLoading(false);
    }
  };

  const refreshSelectedCase = async () => {
    if (selectedCaseId) await handleSelectCase(selectedCaseId);
  };

  const handleSubmitReport = async ({ mode, payload, file }) => {
    setLoading(true);
    setError('');
    setBannerMessage('');
    try {
      const report = mode === 'eml'
        ? await apiClient.createReportEml(file)
        : await apiClient.createReportJson(payload);
      setBannerMessage(`Report accepted and case ${report.case_id} created. Analysis is running asynchronously.`);
      await loadEmployeeReports();
    } catch (err) {
      handleApiError(err);
    } finally {
      setLoading(false);
    }
  };

  const handleStartReview = async (caseId) => {
    setError('');
    try {
      if (selectedCaseDetail?.investigation_status === 'New') {
        const updated = await apiClient.updateCase(caseId, { investigation_status: 'Under Review' });
        const history = await apiClient.listCaseHistory(caseId);
        setSelectedCaseDetail((prev) => ({ ...prev, ...updated, history }));
      }
      setActiveView('review');
    } catch (err) {
      handleApiError(err);
    }
  };

  const handleSubmitVerdict = async ({ caseId, investigation_status, final_classification, note_text }) => {
    setLoading(true);
    setError('');
    try {
      if (selectedCaseDetail?.investigation_status === 'New' && investigation_status === 'Resolved') {
        await apiClient.updateCase(caseId, { investigation_status: 'Under Review' });
      }
      await apiClient.updateCase(caseId, { investigation_status, final_classification });
      if (note_text) await apiClient.addCaseNote(caseId, note_text);
      setBannerMessage(`Verdict saved: ${final_classification} (${investigation_status}).`);
      setActiveView('cases');
      await loadLiveCases();
    } catch (err) {
      handleApiError(err);
    } finally {
      setLoading(false);
    }
  };

  const handleAddNote = async (caseId, noteText) => {
    setLoading(true);
    setError('');
    try {
      await apiClient.addCaseNote(caseId, noteText);
      const history = await apiClient.listCaseHistory(caseId);
      setSelectedCaseDetail((prev) => ({ ...prev, history }));
      setBannerMessage('Investigation note added.');
    } catch (err) {
      handleApiError(err);
    } finally {
      setLoading(false);
    }
  };

  const handleRetryAnalysis = async (reportId) => {
    setLoading(true);
    setError('');
    try {
      await apiClient.retryReportAnalysis(reportId);
      setBannerMessage('Analysis retry started. Refreshing the assessment.');
      await refreshSelectedCase();
    } catch (err) {
      handleApiError(err);
    } finally {
      setLoading(false);
    }
  };

  const handleLogin = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError('');
    try {
      const result = await apiClient.login(loginEmail, loginPassword);
      if (!['Employee', 'Analyst'].includes(result.role)) {
        setError('This role has no frontend workflow in the Sprint 3 MVP.');
        return;
      }
      setAuthSession(result.access_token, result.role);
      setRole(result.role);
      setCases([]);
      setReports([]);
      setSelectedCaseDetail(null);
      setLoginPassword('');
      setActiveView(result.role === 'Analyst' ? 'cases' : 'report');
      setBannerMessage(`Signed in as ${result.role}.`);
    } catch (err) {
      handleApiError(err);
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = () => {
    clearAuthSession();
    setRole('');
    setCases([]);
    setReports([]);
    setSelectedCaseDetail(null);
    setActiveView('report');
    setError('');
    setBannerMessage('Signed out.');
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand"><span className="brand-dot" aria-hidden="true" /><div><h1>PhishGuard AI</h1><span className="brand-sub">Phishing Triage System</span></div></div>
        {role && <nav className="nav-links" aria-label="Main navigation">
          {role === 'Analyst' && <button type="button" className={activeView === 'cases' ? 'nav-btn active' : 'nav-btn'} onClick={() => { setActiveView('cases'); setError(''); }}>Case Queue</button>}
          {role === 'Employee' && <button type="button" className={activeView === 'report' ? 'nav-btn active' : 'nav-btn'} onClick={() => { setActiveView('report'); setError(''); }}>Report Email</button>}
        </nav>}
        <div className="mode-controls">{role ? <><span className="muted">{role}</span><button type="button" className="btn btn-sm btn-secondary" onClick={handleLogout}>Sign Out</button></> : <span className="muted">Sign in required</span>}</div>
      </header>

      <main className="main-container">
        {!role && <section className="panel login-panel" aria-label="Sign in">
          <h2>Sign in to PhishGuard AI</h2>
          <p className="muted">Use an Employee account to submit reports or an Analyst account to review cases.</p>
          <form onSubmit={handleLogin} className="login-form">
            <input type="email" aria-label="Email" placeholder="you@example.test" autoComplete="username" value={loginEmail} onChange={(e) => setLoginEmail(e.target.value)} required />
            <input type="password" aria-label="Password" placeholder="Password" autoComplete="current-password" value={loginPassword} onChange={(e) => setLoginPassword(e.target.value)} required />
            <button type="submit" className="btn btn-primary" disabled={loading}>{loading ? 'Signing in...' : 'Sign In'}</button>
          </form>
        </section>}

        {bannerMessage && <div className="alert alert-success" role="status"><span>{bannerMessage}</span><button type="button" className="close-btn" onClick={() => setBannerMessage('')} aria-label="Dismiss message">×</button></div>}
        {!role && error && <div className="alert alert-error" role="alert">{error}</div>}
        {role === 'Employee' && activeView === 'report' && <ReportEmailScreen onSubmitReport={handleSubmitReport} loading={loading} error={error} reports={reports} reportsLoading={reportsLoading} onRefreshReports={loadEmployeeReports} />}
        {role === 'Analyst' && activeView === 'cases' && <CaseListScreen cases={cases} loading={loading} error={error} filters={filters} onFilterChange={setFilters} onRetry={loadLiveCases} onSelectCase={handleSelectCase} />}
        {role === 'Analyst' && activeView === 'detail' && <CaseDetailScreen caseItem={currentCase} loading={loading} error={error} onBack={() => setActiveView('cases')} onStartReview={handleStartReview} onRetryAnalysis={handleRetryAnalysis} onRefresh={refreshSelectedCase} />}
        {role === 'Analyst' && activeView === 'review' && <AnalystReviewScreen caseItem={currentCase} loading={loading} error={error} onBack={() => setActiveView('detail')} onSubmitVerdict={handleSubmitVerdict} onAddNote={handleAddNote} />}
      </main>
    </div>
  );
}
