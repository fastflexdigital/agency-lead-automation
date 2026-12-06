import AppLayout from "../components/AppLayout";
import Header from "../components/Header";

export default function Dashboard() {
  return (
    <AppLayout>
      <Header title="Dashboard" subtitle="Agency lead overview" />
      <section className="page">
        <p className="muted">Dashboard metrics coming next.</p>
      </section>
    </AppLayout>
  );
}
