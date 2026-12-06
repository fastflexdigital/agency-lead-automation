import { Link } from "react-router-dom";
import StatusBadge from "./StatusBadge";

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString();
}

export default function LeadTable({ leads, loading }) {
  if (loading) {
    return <p className="muted">Loading leads…</p>;
  }
  if (!leads || leads.length === 0) {
    return <p className="muted">No leads found.</p>;
  }

  return (
    <div className="table-wrap">
      <table className="lead-table">
        <thead>
          <tr>
            <th>Name</th>
            <th>Email</th>
            <th>Phone</th>
            <th>Source</th>
            <th>Status</th>
            <th>Created</th>
            <th aria-label="Actions" />
          </tr>
        </thead>
        <tbody>
          {leads.map((lead) => (
            <tr key={lead.id}>
              <td className="lead-table__name">{lead.name}</td>
              <td>{lead.email}</td>
              <td>{lead.phone}</td>
              <td>{lead.source || "—"}</td>
              <td>
                <StatusBadge status={lead.status} />
              </td>
              <td>{formatDate(lead.created_at)}</td>
              <td className="lead-table__actions">
                <Link className="btn btn-small" to={`/leads/${lead.id}`}>
                  View
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
