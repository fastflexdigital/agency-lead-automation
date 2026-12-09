import { useEffect, useState } from "react";
import {
  acceptAIReplySuggestion,
  fetchAIReplySuggestions,
  generateAIReplySuggestion,
  rejectAIReplySuggestion,
  updateAIReplySuggestion,
} from "../services/aiReplies";

const PAGE_SIZE = 10;
const MAX_REPLY_LENGTH = 2000;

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

export default function AISuggestedReplyPanel({ token, leadId }) {
  const [suggestions, setSuggestions] = useState([]);
  const [drafts, setDrafts] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [generating, setGenerating] = useState(false);
  const [page, setPage] = useState(1);
  const [pagination, setPagination] = useState({
    page: 1,
    pages: 0,
    total: 0,
  });
  const [busyIds, setBusyIds] = useState(() => new Set());

  useEffect(() => {
    let cancelled = false;

    async function loadSuggestions() {
      setLoading(true);
      setError("");
      try {
        const data = await fetchAIReplySuggestions(token, leadId, {
          page,
          pageSize: PAGE_SIZE,
        });
        if (!cancelled) {
          const items = data.items || [];
          setSuggestions(items);
          setDrafts((previous) => {
            const next = { ...previous };
            for (const item of items) {
              if (next[item.id] === undefined) {
                next[item.id] = item.draft_text;
              }
            }
            return next;
          });
          setPagination({
            page: data.page ?? page,
            pages: data.pages ?? (items.length > 0 ? 1 : 0),
            total: data.total ?? items.length,
          });
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message || "Failed to load AI reply suggestions.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadSuggestions();
    return () => {
      cancelled = true;
    };
  }, [token, leadId, page]);

  function setSuggestionBusy(suggestionId, isBusy) {
    setBusyIds((previous) => {
      const next = new Set(previous);
      if (isBusy) {
        next.add(suggestionId);
      } else {
        next.delete(suggestionId);
      }
      return next;
    });
  }

  function replaceSuggestion(updated) {
    setSuggestions((previous) =>
      previous.map((item) => (item.id === updated.id ? updated : item)),
    );
    setDrafts((previous) => ({
      ...previous,
      [updated.id]: updated.draft_text,
    }));
  }

  async function handleGenerate() {
    setGenerating(true);
    setError("");
    try {
      const created = await generateAIReplySuggestion(token, leadId);
      if (page !== 1) {
        setPage(1);
      } else {
        setSuggestions((previous) =>
          [created, ...previous].slice(0, PAGE_SIZE),
        );
        setDrafts((previous) => ({
          ...previous,
          [created.id]: created.draft_text,
        }));
        setPagination((previous) => {
          const total = previous.total + 1;
          return {
            ...previous,
            total,
            pages: Math.max(1, Math.ceil(total / PAGE_SIZE)),
          };
        });
      }
    } catch (err) {
      setError(err.message || "Failed to generate an AI reply.");
    } finally {
      setGenerating(false);
    }
  }

  function handleDraftChange(suggestionId, value) {
    setDrafts((previous) => ({ ...previous, [suggestionId]: value }));
  }

  async function handleSave(suggestionId) {
    const draftText = (drafts[suggestionId] || "").trim();
    if (!draftText) {
      setError("Reply draft cannot be empty.");
      return;
    }

    setSuggestionBusy(suggestionId, true);
    setError("");
    try {
      const updated = await updateAIReplySuggestion(
        token,
        suggestionId,
        draftText,
      );
      replaceSuggestion(updated);
    } catch (err) {
      setError(err.message || "Failed to save the reply draft.");
    } finally {
      setSuggestionBusy(suggestionId, false);
    }
  }

  async function handleReview(suggestionId, action) {
    const draftText = (drafts[suggestionId] || "").trim();
    if (action === "accept" && !draftText) {
      setError("Reply draft cannot be empty.");
      return;
    }

    setSuggestionBusy(suggestionId, true);
    setError("");
    try {
      const updated =
        action === "accept"
          ? await acceptAIReplySuggestion(token, suggestionId, draftText)
          : await rejectAIReplySuggestion(token, suggestionId);
      replaceSuggestion(updated);
    } catch (err) {
      setError(err.message || "Failed to review the AI reply.");
    } finally {
      setSuggestionBusy(suggestionId, false);
    }
  }

  return (
    <div className="panel">
      <div className="panel__head">
        <h2 className="panel__title">AI suggested reply</h2>
        <button
          type="button"
          className="btn btn-small"
          onClick={handleGenerate}
          disabled={generating}
        >
          {generating ? "Generating…" : "Generate reply"}
        </button>
      </div>
      <p className="muted ai-reply-note">
        Nothing is sent automatically. Review and edit the draft before using
        it.
      </p>
      {error ? <p className="alert alert--error">{error}</p> : null}
      {loading ? (
        <p className="muted">Loading AI reply suggestions…</p>
      ) : suggestions.length === 0 ? (
        <p className="muted">
          No AI reply draft yet. Generate one when you are ready to review
          suggested wording.
        </p>
      ) : (
        <>
          <div className="ai-suggestion-list">
            {suggestions.map((suggestion) => {
              const isBusy = busyIds.has(suggestion.id);
              const draftText =
                drafts[suggestion.id] ?? suggestion.draft_text;
              const isPending = suggestion.review_status === "Pending";
              return (
                <div
                  className="ai-suggestion"
                  key={suggestion.id}
                  data-testid={`ai-reply-suggestion-${suggestion.id}`}
                >
                  <div className="panel__head">
                    <h3 className="ai-suggestion__title">
                      {isPending ? "Draft reply" : "Reviewed reply"}
                    </h3>
                    <span
                      className={reviewBadgeClass(suggestion.review_status)}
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
                      <span className="detail-field__label">Generated</span>
                      <span className="detail-field__value">
                        {formatDateTime(suggestion.created_at)}
                      </span>
                    </div>
                    {suggestion.reviewed_at ? (
                      <div className="detail-field">
                        <span className="detail-field__label">Reviewed</span>
                        <span className="detail-field__value">
                          {formatDateTime(suggestion.reviewed_at)}
                        </span>
                      </div>
                    ) : null}
                  </div>
                  {isPending ? (
                    <>
                      <label className="field ai-reply-editor">
                        <span>Draft</span>
                        <textarea
                          aria-label={`Reply draft ${suggestion.id}`}
                          value={draftText}
                          onChange={(event) =>
                            handleDraftChange(
                              suggestion.id,
                              event.target.value,
                            )
                          }
                          rows={6}
                          maxLength={MAX_REPLY_LENGTH}
                          disabled={isBusy}
                        />
                      </label>
                      <div className="form-actions">
                        <button
                          type="button"
                          className="btn btn-primary"
                          aria-label={`Accept AI reply suggestion ${suggestion.id}`}
                          onClick={() =>
                            handleReview(suggestion.id, "accept")
                          }
                          disabled={isBusy || !draftText.trim()}
                        >
                          {isBusy ? "Saving…" : "Accept"}
                        </button>
                        <button
                          type="button"
                          className="btn"
                          aria-label={`Save AI reply suggestion ${suggestion.id}`}
                          onClick={() => handleSave(suggestion.id)}
                          disabled={isBusy || !draftText.trim()}
                        >
                          Save draft
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger"
                          aria-label={`Reject AI reply suggestion ${suggestion.id}`}
                          onClick={() =>
                            handleReview(suggestion.id, "reject")
                          }
                          disabled={isBusy}
                        >
                          Reject
                        </button>
                      </div>
                    </>
                  ) : (
                    <p className="detail-message">{suggestion.draft_text}</p>
                  )}
                </div>
              );
            })}
          </div>
          {pagination.pages > 1 ? (
            <div className="pagination">
              <button
                type="button"
                className="btn btn-small"
                onClick={() => setPage((previous) => previous - 1)}
                disabled={page <= 1 || loading}
                aria-label="Previous reply page"
              >
                Previous
              </button>
              <span className="pagination__info">
                Page {page} of {pagination.pages}
              </span>
              <button
                type="button"
                className="btn btn-small"
                onClick={() => setPage((previous) => previous + 1)}
                disabled={page >= pagination.pages || loading}
                aria-label="Next reply page"
              >
                Next
              </button>
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}
