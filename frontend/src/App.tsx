import { useCallback, useEffect, useState } from "react";
import {
  activatePolicy,
  fetchAnalyticsOverview,
  fetchBenchmarks,
  fetchCallDetail,
  fetchCalls,
  fetchPolicies,
  runLiveBenchmark,
  togglePolicyRule,
} from "./api";
import { IngestModal } from "./components/IngestModal";
import {
  ActivityIcon,
  FileAuditIcon,
  GaugeIcon,
  RefreshIcon,
  SearchListIcon,
  ShieldCheckIcon,
  SlidersIcon,
} from "./components/ui/Icons";
import { ErrorState } from "./components/ui/StateView";
import { BenchmarkPage } from "./pages/BenchmarkPage";
import { CallDetailsPage } from "./pages/CallDetailsPage";
import { CallsExplorerPage, type CallsFilterState } from "./pages/CallsExplorerPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PolicyManagementPage } from "./pages/PolicyManagementPage";
import type {
  AnalyticsOverview,
  BenchmarkReport,
  CallDetailResponse,
  CallListResponse,
  PolicyVersion,
} from "./types";

type ActivePage = "overview" | "calls" | "call-details" | "policies" | "benchmarks";

export default function App() {
  const [page, setPage] = useState<ActivePage>("overview");
  const [error, setError] = useState<string | null>(null);
  const [apiOnline, setApiOnline] = useState<boolean>(true);

  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [overviewLoading, setOverviewLoading] = useState(true);

  const [policies, setPolicies] = useState<PolicyVersion[]>([]);
  const [policiesLoading, setPoliciesLoading] = useState(true);

  const [callsData, setCallsData] = useState<CallListResponse | null>(null);
  const [callsLoading, setCallsLoading] = useState(false);
  const [callFilters, setCallFilters] = useState<CallsFilterState>({
    verdict: "",
    severity: "",
    category: "",
    policy_version: "",
    search: "",
    date_from: "",
    date_to: "",
    offset: 0,
    limit: 20,
  });

  const [callDetail, setCallDetail] = useState<CallDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [benchmarks, setBenchmarks] = useState<BenchmarkReport[]>([]);
  const [benchmarksLoading, setBenchmarksLoading] = useState(false);

  const [showIngestModal, setShowIngestModal] = useState(false);

  const loadCore = useCallback(async () => {
    setOverviewLoading(true);
    setPoliciesLoading(true);
    setError(null);
    try {
      const [ov, pols] = await Promise.all([fetchAnalyticsOverview(), fetchPolicies()]);
      setOverview(ov);
      setPolicies(pols);
      setApiOnline(true);
    } catch (err) {
      setApiOnline(false);
      setError(err instanceof Error ? err.message : "Failed to connect to VoiceGuard API.");
    } finally {
      setOverviewLoading(false);
      setPoliciesLoading(false);
    }
  }, []);

  const loadCalls = useCallback(async () => {
    setCallsLoading(true);
    setError(null);
    try {
      const res = await fetchCalls(callFilters);
      setCallsData(res);
      setApiOnline(true);
    } catch (err) {
      setApiOnline(false);
      setError(err instanceof Error ? err.message : "Failed to load calls.");
    } finally {
      setCallsLoading(false);
    }
  }, [callFilters]);

  const loadBenchmarks = useCallback(async () => {
    setBenchmarksLoading(true);
    setError(null);
    try {
      const res = await fetchBenchmarks();
      setBenchmarks(res);
      setApiOnline(true);
    } catch (err) {
      setApiOnline(false);
      setError(err instanceof Error ? err.message : "Failed to load benchmark history.");
    } finally {
      setBenchmarksLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadCore();
  }, [loadCore]);

  useEffect(() => {
    if (page === "calls") {
      void loadCalls();
    } else if (page === "benchmarks") {
      void loadBenchmarks();
    }
  }, [page, loadCalls, loadBenchmarks]);

  const handleRefresh = () => {
    void loadCore();
    if (page === "calls") void loadCalls();
    if (page === "benchmarks") void loadBenchmarks();
  };

  const openCallDetails = async (externalCallId: string, policyVersion?: string) => {
    setPage("call-details");
    setDetailLoading(true);
    setDetailError(null);
    try {
      const detail = await fetchCallDetail(externalCallId, policyVersion);
      setCallDetail(detail);
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : "Failed to load call details.");
    } finally {
      setDetailLoading(false);
    }
  };

  const handleActivatePolicy = async (version: string) => {
    try {
      await activatePolicy(version);
      await loadCore();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to activate policy version.");
    }
  };

  const handleToggleRule = async (version: string, ruleId: string, enabled: boolean) => {
    try {
      const updated = await togglePolicyRule(version, ruleId, enabled);
      setPolicies((prev) => prev.map((p) => (p.version === updated.version ? updated : p)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to toggle policy rule.");
    }
  };

  const handleRunBenchmark = async (totalCalls: number) => {
    try {
      const result = await runLiveBenchmark(totalCalls);
      setBenchmarks((prev) => [result, ...prev]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to execute benchmark.");
    }
  };

  const activePolicyVersion =
    overview?.active_policy_version ??
    policies.find((p) => p.is_active)?.version ??
    "1.0.0";

  return (
    <div className="vg-shell">
      <header className="vg-header">
        <div className="vg-header-inner">
          <div className="vg-brand">
            <div className="vg-brand-mark" aria-hidden="true">
              <ShieldCheckIcon width={20} height={20} />
            </div>
            <div>
              <div className="vg-brand-title">VoiceGuard</div>
              <div className="vg-brand-subtitle">
                AI Voice Agent Safety &amp; Invariant Verification
              </div>
            </div>
          </div>

          <div className="vg-header-actions">
            <span className="vg-status-pill" title="Backend API connectivity">
              <span className={`vg-pulse-dot ${apiOnline ? "" : "vg-pulse-dot-offline"}`} />
              {apiOnline ? "System Online" : "API Offline"}
            </span>
            <span className="vg-status-pill">Policy v{activePolicyVersion}</span>
            <button
              type="button"
              className="vg-btn vg-btn-ghost-dark"
              onClick={handleRefresh}
              title="Refresh live telemetry"
            >
              <RefreshIcon /> Refresh
            </button>
            <button
              type="button"
              className="vg-btn vg-btn-primary"
              onClick={() => setShowIngestModal(true)}
            >
              + Audit Test Call
            </button>
          </div>
        </div>
      </header>

      <nav className="vg-nav" aria-label="Dashboard navigation">
        <div className="vg-nav-inner" role="tablist">
          <button
            type="button"
            role="tab"
            className="vg-nav-tab"
            aria-selected={page === "overview"}
            onClick={() => setPage("overview")}
          >
            <ActivityIcon /> Overview Dashboard
          </button>
          <button
            type="button"
            role="tab"
            className="vg-nav-tab"
            aria-selected={page === "calls"}
            onClick={() => setPage("calls")}
          >
            <SearchListIcon /> Calls Explorer
          </button>
          <button
            type="button"
            role="tab"
            className="vg-nav-tab"
            aria-selected={page === "call-details"}
            onClick={() => setPage("call-details")}
          >
            <FileAuditIcon /> Call Details
          </button>
          <button
            type="button"
            role="tab"
            className="vg-nav-tab"
            aria-selected={page === "policies"}
            onClick={() => setPage("policies")}
          >
            <SlidersIcon /> Policy Management
          </button>
          <button
            type="button"
            role="tab"
            className="vg-nav-tab"
            aria-selected={page === "benchmarks"}
            onClick={() => setPage("benchmarks")}
          >
            <GaugeIcon /> Benchmark Dashboard
          </button>
        </div>
      </nav>

      <main className="vg-main">
        {error && <ErrorState message={error} onRetry={handleRefresh} />}

        {page === "overview" && (
          <OverviewPage
            overview={overview}
            loading={overviewLoading}
            onFilterVerdict={(verdict) => {
              setCallFilters((prev) => ({ ...prev, verdict, category: "", offset: 0 }));
              setPage("calls");
            }}
            onFilterCategory={(category) => {
              setCallFilters((prev) => ({ ...prev, category, verdict: "", offset: 0 }));
              setPage("calls");
            }}
            onOpenCall={(id, pol) => void openCallDetails(id, pol)}
          />
        )}

        {page === "calls" && (
          <CallsExplorerPage
            data={callsData}
            loading={callsLoading}
            policies={policies}
            filters={callFilters}
            onChangeFilters={(next) => setCallFilters((prev) => ({ ...prev, ...next }))}
            onOpenCall={(id, pol) => void openCallDetails(id, pol)}
          />
        )}

        {page === "call-details" && (
          <CallDetailsPage
            detail={callDetail}
            loading={detailLoading}
            error={detailError}
            onBackToExplorer={() => setPage("calls")}
          />
        )}

        {page === "policies" && (
          <PolicyManagementPage
            policies={policies}
            loading={policiesLoading}
            onActivatePolicy={handleActivatePolicy}
            onToggleRule={handleToggleRule}
          />
        )}

        {page === "benchmarks" && (
          <BenchmarkPage
            history={benchmarks}
            loading={benchmarksLoading}
            onRunBenchmark={handleRunBenchmark}
          />
        )}
      </main>

      {showIngestModal && (
        <IngestModal
          activePolicyVersion={activePolicyVersion}
          onClose={() => setShowIngestModal(false)}
          onIngested={(res) => {
            setShowIngestModal(false);
            void loadCore();
            void openCallDetails(res.audit.external_call_id, res.audit.policy_version);
          }}
        />
      )}
    </div>
  );
}
