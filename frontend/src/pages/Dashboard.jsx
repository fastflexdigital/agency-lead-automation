import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import AppLayout from "../components/AppLayout";
import Header from "../components/Header";
import LeadTable from "../components/LeadTable";
import StatCard from "../components/StatCard";
import { useAuth } from "../context/AuthContext";
import { fetchDashboardStats, fetchLeads } from "../services/leads";

export default function Dashboard() {
  const { token } = useAuth();
  const [stats, setStats] = useState(null);
  const [recent, setRecent] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      setError("");
      try {
        const [statsData, leadsData] = await Promise.all([
          fetchDashboardStats(token),
          fetchLeads(token, {
            page: 1,
            page_size: 5,
            sort_by: "created_at",
            sort_dir: "desc",
          }),
        ]);
        if (!cancelled) {
          setStats(statsData);
          setRecent(leadsData.items);
        }
      } catch (err) {
        if (!cancelled) setError(err.message || "Failed to load dashboard.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [token]);

  const maxSource = useMemo(() => {
    const counts = stats?.by_source?.map((item) => item.count) ?? [0];
    return Math.max(1, ...counts);
  }, [stats]);

  const maxDaily = useMemo(() => {
    const counts = stats?.leads_over_time?.map((item) => item.count) ?? [0];
    return Math.max(1, ...counts);
  }, [stats]);

  return (
    <AppLayout>
      <Header title="Dashboard" subtitle="Agency lead overview" />
      <section className="page">
        {error ? <p className="alert alert--error">{error}</p> : null}
        {loading ? (
          <p className="muted">Loading dashboard…</p>
        ) : !stats ? (
          <p className="muted">
            Dashboard data is unavailable. Please refresh and try again.
          </p>
        ) : (
          <>
            <div className="stat-grid">
              <StatCard label="Total leads" value={stats.total_leads} />
              <StatCard label="New" value={stats.new} accent="blue" />
              <StatCard label="Contacted" value={stats.contacted} accent="amber" />
              <StatCard label="Qualified" value={stats.qualified} accent="purple" />
              <StatCard label="Converted" value={stats.converted} accent="green" />
              <StatCard label="Lost" value={stats.lost} accent="red" />
            </div>

            <div className="dashboard-grid">
              <div className="panel">
                <div className="panel__head">
                  <h2 className="panel__title">Latest leads</h2>
                  <Link className="btn btn-small" to="/leads">
                    View all
                  </Link>
                </div>
                <LeadTable leads={recent} loading={false} />
              </div>

              <div className="panel">
                <div className="panel__head">
                  <h2 className="panel__title">Leads by source</h2>
                </div>
                {stats.by_source.length === 0 ? (
                  <p className="muted">No source data yet.</p>
                ) : (
                  <div className="source-list">
                    {stats.by_source.map((item) => (
                      <div className="source-row" key={item.source}>
                        <span className="source-row__label" title={item.source}>
                          {item.source}
                        </span>
                        <span className="source-row__track">
                          <span
                            className="source-row__bar"
                            style={{
                              width: `${(item.count / maxSource) * 100}%`,
                            }}
                          />
                        </span>
                        <span className="source-row__count">{item.count}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div className="panel">
              <div className="panel__head">
                <h2 className="panel__title">Leads over the last 30 days</h2>
              </div>
              {stats.leads_over_time.length === 0 ? (
                <p className="muted">No recent lead activity.</p>
              ) : (
                <div className="trend">
                  {stats.leads_over_time.map((day) => (
                    <div
                      className="trend__col"
                      key={day.date}
                      title={`${day.date}: ${day.count}`}
                    >
                      <span
                        className="trend__bar"
                        style={{
                          height: `${Math.max(6, (day.count / maxDaily) * 100)}%`,
                        }}
                      />
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </section>
    </AppLayout>
  );
}
