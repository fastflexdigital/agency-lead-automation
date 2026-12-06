import { useAuth } from "../context/AuthContext";

export default function Header({ title, subtitle }) {
  const { user, logout } = useAuth();

  return (
    <header className="app-header">
      <div className="app-header__titles">
        <h1>{title}</h1>
        {subtitle ? <p className="muted">{subtitle}</p> : null}
      </div>
      <div className="app-header__user">
        {user ? (
          <span className="app-header__identity">
            {user.full_name || user.email}
            <span className="pill">{user.role}</span>
          </span>
        ) : null}
        <button type="button" className="btn btn-ghost" onClick={logout}>
          Log out
        </button>
      </div>
    </header>
  );
}
