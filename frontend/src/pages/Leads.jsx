import { useEffect, useState } from "react";
import AppLayout from "../components/AppLayout";
import Header from "../components/Header";
import LeadTable from "../components/LeadTable";
import { useAuth } from "../context/AuthContext";
import { fetchLeads } from "../services/leads";

const STATUSES = ["New", "Contacted", "Qualified", "Converted", "Lost"];
const PAGE_SIZE = 10;

export default function Leads() {
  const { token } = useAuth();
  const [data, setData] = useState({
    items: [],
    total: 0,
    page: 1,
    pages: 0,
  });
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [status, setStatus] = useState("");
  const [source, setSource] = useState("");
  const [sortBy, setSortBy] = useState("created_at");
  const [sortDir, setSortDir] = useState("desc");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(search.trim()), 300);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    setPage(1);
  }, [debouncedSearch, status, source, sortBy, sortDir]);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      setError("");
      try {
        const result = await fetchLeads(token, {
          page,
          page_size: PAGE_SIZE,
          search: debouncedSearch || undefined,
          status: status || undefined,
          source: source || undefined,
          sort_by: sortBy,
          sort_dir: sortDir,
        });
        if (!cancelled) setData(result);
      } catch (err) {
        if (!cancelled) setError(err.message || "Failed to load leads.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [token, page, debouncedSearch, status, source, sortBy, sortDir]);

  const hasFilters = Boolean(search || status || source);

  function clearFilters() {
    setSearch("");
    setStatus("");
    setSource("");
  }

  function handleSortChange(event) {
    const [nextSortBy, nextSortDir] = event.target.value.split(":");
    setSortBy(nextSortBy);
    setSortDir(nextSortDir);
  }

  const currentPage = data.pages === 0 ? 0 : data.page;

  return (
    <AppLayout>
      <Header title="Leads" subtitle="Search, filter, and manage every lead" />
      <section className="page">
        <div className="panel">
          <div className="toolbar">
            <input
              className="input search-input"
              type="search"
              placeholder="Search by name or email…"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
            <select
              className="select"
              value={status}
              onChange={(event) => setStatus(event.target.value)}
            >
              <option value="">All statuses</option>
              {STATUSES.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
            <input
              className="input"
              placeholder="Source"
              value={source}
              onChange={(event) => setSource(event.target.value)}
            />
            <select
              className="select"
              value={`${sortBy}:${sortDir}`}
              onChange={handleSortChange}
            >
              <option value="created_at:desc">Newest first</option>
              <option value="created_at:asc">Oldest first</option>
              <option value="name:asc">Name A–Z</option>
              <option value="name:desc">Name Z–A</option>
              <option value="status:asc">Status A–Z</option>
            </select>
            {hasFilters ? (
              <button
                type="button"
                className="btn btn-ghost btn-small"
                onClick={clearFilters}
              >
                Clear
              </button>
            ) : null}
          </div>
        </div>

        <div className="panel">
          {error ? <p className="alert alert--error">{error}</p> : null}
          <LeadTable leads={data.items} loading={loading} />
          <div className="pagination">
            <span className="pagination__info">
              {data.total} lead{data.total === 1 ? "" : "s"}
              {data.pages > 0 ? ` · Page ${currentPage} of ${data.pages}` : ""}
            </span>
            <div className="pagination__actions">
              <button
                type="button"
                className="btn btn-small"
                disabled={loading || page <= 1}
                onClick={() => setPage((value) => Math.max(1, value - 1))}
              >
                Previous
              </button>
              <button
                type="button"
                className="btn btn-small"
                disabled={loading || data.pages === 0 || page >= data.pages}
                onClick={() => setPage((value) => value + 1)}
              >
                Next
              </button>
            </div>
          </div>
        </div>
      </section>
    </AppLayout>
  );
}
