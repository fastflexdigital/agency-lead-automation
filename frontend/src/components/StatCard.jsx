export default function StatCard({ label, value, accent }) {
  return (
    <div className="stat-card">
      <span className="stat-card__label">{label}</span>
      <span
        className={`stat-card__value${accent ? ` stat-card__value--${accent}` : ""}`}
      >
        {value}
      </span>
    </div>
  );
}
