import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import AppLayout from "../components/AppLayout";
import Header from "../components/Header";
import StatusBadge from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import {
  acceptAISuggestion,
  fetchAISuggestions,
  generateAISuggestion,
  rejectAISuggestion,
} from "../services/aiSuggestions";
import { deleteLead, fetchLead, updateLead } from "../services/leads";

const STATUSES = ["New", "Contacted", "Qualified", "Converted", "Lost"];

function formatDateTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString();
}

function reviewBadgeClass(status) {
  if (status === "Accepted") return "badge badge--ai-accepted";
  if (status === "Rejected") return "badge badge--ai-rejected";
  return "badge badge--ai-pending";
}

export default function LeadDetails() {
  const { id } = useParams();
  const { token } = useAuth();
  const navigate = useNavigate();

  const [lead, setLead] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [suggestions, setSuggestions] = useState([]);
  const [aiLoading, setAiLoading] = useState(true);
  const [aiError, setAiError] = useState("");
  const [aiGenerating, setAiGenerating] = useState(false);
  const [reviewingSuggestionIds, setReviewingSuggestionIds] = useState(
    () => new Set(),
  );
  const [form, setForm] = useState({
    status: "New",
    lost_reason: "",
    company: "",
    source: "",
    message: "",
  });

  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      setError("");
      try {
        const data = await fetchLead(token, id);
        if (!cancelled) {
          setLead(data);
          setForm({
            status: data.status,
            lost_reason: data.lost_reason || "",
            company: data.company || "",
            source: data.source || "",
            message: data.message || "",
          });
        }
      } catch (err) {
        if (!cancelled) setError(err.message || "Failed to load lead.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [token, id]);

  useEffect(() => {
    let cancelled = false;

    async function loadSuggestions() {
      setAiLoading(true);
      setAiError("");
      try {
        const data = await fetchAISuggestions(token, id);
        if (!cancelled) setSuggestions(data.items || []);
      } catch (err) {
        if (!cancelled) {
          setAiError(err.message || "Failed to load AI suggestions.");
        }
      } finally {
        if (!cancelled) setAiLoading(false);
      }
    }

    loadSuggestions();
    return () => {
      cancelled = true;
    };
  }, [token, id]);

  function handleChange(event) {
    const { name, value } = event.target;
    setForm((previous) => ({ ...previous, [name]: value }));
    setSaved(false);
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setSaved(false);
    try {
      const payload = {
        status: form.status,
        company: form.company.trim() || null,
        source: form.source.trim() || null,
        message: form.message.trim() || null,
      };
      if (form.status === "Lost") {
        payload.lost_reason = form.lost_reason.trim() || null;
      }
      const updated = await updateLead(token, id, payload);
      setLead(updated);
      setForm({
        status: updated.status,
        lost_reason: updated.lost_reason || "",
        company: updated.company || "",
        source: updated.source || "",
        message: updated.message || "",
      });
      setSaved(true);
    } catch (err) {
      setError(err.message || "Failed to update lead.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete() {
    if (!window.confirm("Delete this lead permanently? This cannot be undone.")) {
      return;
    }
    setDeleting(true);
    setError("");
    try {
      await deleteLead(token, id);
      navigate("/leads", { replace: true });
    } catch (err) {
      setError(err.message || "Failed to delete lead.");
      setDeleting(false);
    }
  }

  async function handleGenerateSuggestion() {
    setAiGenerating(true);
    setAiError("");
    try {
      const created = await generateAISuggestion(token, id);
      setSuggestions((previous) => [created, ...previous]);
    } catch (err) {
      setAiError(err.message || "Failed to generate AI suggestion.");
    } finally {
      setAiGenerating(false);
    }
  }

  function setSuggestionReviewing(suggestionId, isReviewing) {
    setReviewingSuggestionIds((previous) => {
      const next = new Set(previous);
      if (isReviewing) {
        next.add(suggestionId);
      } else {
        next.delete(suggestionId);
      }
      return next;
    });
  }

  async function handleReviewSuggestion(suggestionId, action) {
    setSuggestionReviewing(suggestionId, true);
    setAiError("");
    try {
      const updated =
        action === "accept"
          ? await acceptAISuggestion(token, suggestionId)
          : await rejectAISuggestion(token, suggestionId);
      setSuggestions((previous) =>
        previous.map((item) => (item.id === updated.id ? updated : item)),
      );
    } catch (err) {
      setAiError(err.message || "Failed to review AI suggestion.");
    } finally {
      setSuggestionReviewing(suggestionId, false);
    }
  }

  return (
    <AppLayout>
      <Header
        title="Lead details"
        subtitle={lead ? lead.name : `Lead #${id}`}
      />
      <section className="page">
        <div className="toolbar">
          <Link className="btn btn-small" to="/leads">
            ← Back to leads
          </Link>
        </div>

        {error ? <p className="alert alert--error">{error}</p> : null}

        {loading ? (
          <p className="muted">Loading lead…</p>
        ) : !lead ? (
          <div className="empty-state">
            <p>Lead not found.</p>
            <Link className="btn btn-small" to="/leads">
              Back to leads
            </Link>
          </div>
        ) : (
          <>
            <div className="panel">
              <div className="panel__head">
                <h2 className="panel__title">{lead.name}</h2>
                <StatusBadge status={lead.status} />
              </div>
              <div className="detail-grid">
                <div className="detail-field">
                  <span className="detail-field__label">Email</span>
                  <span className="detail-field__value">{lead.email}</span>
                </div>
                <div className="detail-field">
                  <span className="detail-field__label">Phone</span>
                  <span className="detail-field__value">{lead.phone}</span>
                </div>
                <div className="detail-field">
                  <span className="detail-field__label">Company</span>
                  <span className="detail-field__value">
                    {lead.company || "—"}
                  </span>
                </div>
                <div className="detail-field">
                  <span className="detail-field__label">Source</span>
                  <span className="detail-field__value">
                    {lead.source || "—"}
                  </span>
                </div>
                <div className="detail-field">
                  <span className="detail-field__label">Created</span>
                  <span className="detail-field__value">
                    {formatDateTime(lead.created_at)}
                  </span>
                </div>
                <div className="detail-field">
                  <span className="detail-field__label">Updated</span>
                  <span className="detail-field__value">
                    {formatDateTime(lead.updated_at)}
                  </span>
                </div>
              </div>
              {lead.message ? (
                <>
                  <span
                    className="detail-field__label"
                    style={{ display: "block", marginTop: 18 }}
                  >
                    Message
                  </span>
                  <p className="detail-message">{lead.message}</p>
                </>
              ) : null}
            </div>

            <div className="panel">
              <div className="panel__head">
                <h2 className="panel__title">AI suggestion</h2>
                <button
                  type="button"
                  className="btn btn-small"
                  onClick={handleGenerateSuggestion}
                  disabled={aiGenerating || loading}
                >
                  {aiGenerating
                    ? "Generating…"
                    : suggestions.length > 0
                      ? "Generate new"
                      : "Generate suggestion"}
                </button>
              </div>
              {aiError ? <p className="alert alert--error">{aiError}</p> : null}
              {aiLoading ? (
                <p className="muted">Loading AI suggestions…</p>
              ) : suggestions.length === 0 ? (
                <p className="muted">
                  No AI suggestion yet. Generate one to help categorize this
                  lead.
                </p>
              ) : (
                <div className="ai-suggestion-list">
                  {suggestions.map((suggestion) => {
                    const isReviewing = reviewingSuggestionIds.has(
                      suggestion.id,
                    );
                    return (
                      <div
                        className="ai-suggestion"
                        key={suggestion.id}
                        data-testid={`ai-suggestion-${suggestion.id}`}
                      >
                        <div className="panel__head">
                          <h3 className="ai-suggestion__title">
                            {suggestion.category}
                          </h3>
                          <span
                            className={reviewBadgeClass(
                              suggestion.review_status,
                            )}
                          >
                            {suggestion.review_status}
                          </span>
                        </div>
                        <div className="detail-grid">
                          <div className="detail-field">
                            <span className="detail-field__label">Model</span>
                            <span className="detail-field__value">
                              {suggestion.model_name}
                            </span>
                          </div>
                          <div className="detail-field">
                            <span className="detail-field__label">
                              Generated
                            </span>
                            <span className="detail-field__value">
                              {formatDateTime(suggestion.created_at)}
                            </span>
                          </div>
                          {suggestion.reviewed_at ? (
                            <div className="detail-field">
                              <span className="detail-field__label">
                                Reviewed
                              </span>
                              <span className="detail-field__value">
                                {formatDateTime(suggestion.reviewed_at)}
                              </span>
                            </div>
                          ) : null}
                        </div>
                        <span
                          className="detail-field__label"
                          style={{ display: "block", marginTop: 18 }}
                        >
                          Summary
                        </span>
                        <p className="detail-message">{suggestion.summary}</p>
                        {suggestion.review_status === "Pending" ? (
                          <div className="form-actions">
                            <button
                              type="button"
                              className="btn btn-primary"
                              aria-label={`Accept AI suggestion ${suggestion.id}`}
                              onClick={() =>
                                handleReviewSuggestion(
                                  suggestion.id,
                                  "accept",
                                )
                              }
                              disabled={isReviewing}
                            >
                              {isReviewing ? "Saving…" : "Accept"}
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger"
                              aria-label={`Reject AI suggestion ${suggestion.id}`}
                              onClick={() =>
                                handleReviewSuggestion(
                                  suggestion.id,
                                  "reject",
                                )
                              }
                              disabled={isReviewing}
                            >
                              {isReviewing ? "Saving…" : "Reject"}
                            </button>
                          </div>
                        ) : null}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            <form className="panel" onSubmit={handleSubmit}>
              <div className="panel__head">
                <h2 className="panel__title">Update lead</h2>
              </div>
              <div className="form-grid">
                <label className="field">
                  <span>Status</span>
                  <select
                    name="status"
                    value={form.status}
                    onChange={handleChange}
                  >
                    {STATUSES.map((item) => (
                      <option key={item} value={item}>
                        {item}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  <span>Company</span>
                  <input
                    name="company"
                    value={form.company}
                    onChange={handleChange}
                    placeholder="Company name"
                  />
                </label>
                <label className="field">
                  <span>Source</span>
                  <input
                    name="source"
                    value={form.source}
                    onChange={handleChange}
                    placeholder="e.g. website"
                  />
                </label>
                {form.status === "Lost" ? (
                  <label className="field">
                    <span>Lost reason</span>
                    <input
                      name="lost_reason"
                      value={form.lost_reason}
                      onChange={handleChange}
                      placeholder="Why was this lead lost?"
                    />
                  </label>
                ) : null}
              </div>
              <label className="field" style={{ marginTop: 16 }}>
                <span>Message</span>
                <textarea
                  name="message"
                  rows={4}
                  value={form.message}
                  onChange={handleChange}
                  placeholder="Notes or message"
                />
              </label>
              <div className="form-actions">
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={saving}
                >
                  {saving ? "Saving…" : "Save changes"}
                </button>
                <button
                  type="button"
                  className="btn btn-danger"
                  onClick={handleDelete}
                  disabled={deleting}
                >
                  {deleting ? "Deleting…" : "Delete lead"}
                </button>
                {saved ? (
                  <span className="alert alert--success">Saved.</span>
                ) : null}
              </div>
            </form>
          </>
        )}
      </section>
    </AppLayout>
  );
}
