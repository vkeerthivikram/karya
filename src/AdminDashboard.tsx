import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  ChevronRight,
  FolderKanban,
  History,
  Sparkles,
  UserPlus,
  Users,
} from "lucide-react";
import { panels } from "./routes";
import "./adminHome.css";

const categories = [
  ["admin", "Admins", "#7338ac"],
  ["manager", "Managers", "#c24474"],
  ["member", "Employees", "#ed937a"],
  ["suspended", "Suspended accounts", "#b19850"],
] as const;

function RoleChart({ users }) {
  const [highlight, setHighlight] = useState("");
  const counts = categories.map(([role, label, color]) => ({
    role,
    label,
    color,
    count: users.filter((u) => u.role === role).length,
  }));
  const total = counts.reduce((sum, x) => sum + x.count, 0);
  const selected = counts.find((x) => x.role === highlight);
  let offset = 0;
  const slices = counts
    .filter((x) => x.count)
    .map((x) => {
      const start = offset;
      const share = (100 * x.count) / total;
      offset += share;
      return { ...x, start, share };
    });
  return (
    <div className="controlBox">
      <h2>Role breakdown</h2>
      <div className="roleBreakdown">
        <div className="roleWheel">
          <svg viewBox="0 0 100 100" aria-hidden="true">
            {slices.map(({ role, color, start, share }) => (
              <Link
                key={role}
                tabIndex={-1}
                to={panels.Users + "?role=" + role}
                onMouseEnter={() => setHighlight(role)}
                onMouseLeave={() => setHighlight("")}
              >
                <circle
                  cx="50"
                  cy="50"
                  r="43"
                  fill="none"
                  stroke={color}
                  strokeWidth={highlight === role ? 13 : 10}
                  pathLength="100"
                  strokeDasharray={share + " " + (100 - share)}
                  strokeDashoffset={-start}
                  transform="rotate(-90 50 50)"
                />
              </Link>
            ))}
          </svg>
          <Link
            className="wheelCenter"
            to={panels.Users}
            aria-label={"View all " + total + " accounts"}
          >
            <b key={highlight}>
              {selected
                ? Math.round((100 * selected.count) / (total || 1)) + "%"
                : total}
            </b>
            {selected?.role === "suspended"
              ? "Suspended"
              : (selected?.label ?? "Accounts")}
          </Link>
        </div>
        <div>
          {counts.map(({ role, label, count, color }) => (
            <Link
              key={role}
              to={panels.Users + "?role=" + role}
              className="roleKey"
              onFocus={() => setHighlight(role)}
              onBlur={() => setHighlight("")}
              onMouseEnter={() => setHighlight(role)}
              onMouseLeave={() => setHighlight("")}
            >
              <i style={{ background: color }} />
              {label}
              <b>{count}</b>
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}

export function AdminDashboard({ s, user, events }) {
  const navigate = useNavigate();
  const registrations = s.users.filter((u) => u.role === "pending");
  const changes = s.members.filter((m) => m.pending);
  const pending = registrations.length + changes.length;
  const owned = new Map<number, number>();
  for (const p of s.oversight)
    owned.set(p.manager, (owned.get(p.manager) ?? 0) + 1);
  const { used, limit } = s.settings;
  const fraction = limit > 0 ? Math.min(1, used / limit) : 0;
  return (
    <div className="adminHome horizon">
      <div className="controlTop">
        <div>
          <h1>Workspace control</h1>
          <p>{!s.projects.length ? "Welcome to Karya" : s.me.name}</p>
        </div>
        <Link to={panels["Audit log"]}>
          <History />
          Audit log
        </Link>
      </div>
      <div className="controlGrid">
        <div className="beaconScene">
          <span aria-hidden="true" className="beaconBeam" />
          <Link className="pendingTotal" to={panels.Approvals}>
            <strong key={pending}>{pending}</strong>
            <span>
              Pending
              <br />
              requests
            </span>
          </Link>
          <button
            className="primary"
            onClick={() => navigate(panels.Approvals)}
          >
            Manage access <ArrowRight />
          </button>
        </div>
        <RoleChart users={s.users} />
      </div>
      <h2 className="queueTitle">Review queue</h2>
      <div className="controlGrid queues">
        <Link to={panels.Approvals + "?kind=account"}>
          <UserPlus />
          <span>
            Account requests
            <small>
              {registrations.length
                ? registrations
                    .slice(0, 3)
                    .map((u) => u.name || u.email)
                    .join(", ")
                : "No registrations waiting"}
            </small>
          </span>
          <b>{registrations.length}</b>
          <ChevronRight />
        </Link>
        <Link to={panels.Approvals + "?kind=membership"}>
          <Users />
          <span>
            Project membership
            <small>
              {changes.length
                ? changes
                    .slice(0, 2)
                    .map(
                      (m) =>
                        (m.pending === "add" ? "Add " : "Remove ") +
                        user(m.user) +
                        " · #" +
                        m.project,
                    )
                    .join(", ")
                : "No membership changes waiting"}
            </small>
          </span>
          <b>{changes.length}</b>
          <ChevronRight />
        </Link>
      </div>
      <div className="controlGrid">
        <div className="controlBox">
          <h2>
            <FolderKanban />
            <Link to={panels.Ownership}>
              Project ownership · {s.oversight.length} ↗
            </Link>
          </h2>
          {!owned.size && <p>No projects yet.</p>}
          <div className="ownerGraph">
            {Array.from(owned)
              .sort((a, b) => b[1] - a[1])
              .map(([id, n]) => (
                <Link key={id} to={panels.Ownership + "?manager=" + id}>
                  <strong>{user(id)}</strong>
                  <span>
                    <i
                      style={{
                        transform: "scaleX(" + n / s.oversight.length + ")",
                      }}
                    />
                  </span>
                  <b>{n}</b>
                </Link>
              ))}
          </div>
        </div>
        <Link to={panels["Reminders & AI"]} className="controlBox quota">
          <h2>
            <Sparkles />
            Monthly AI usage ↗
          </h2>
          <div className="usageBody">
            <div className="quotaArc">
              <div
                style={{
                  backgroundImage:
                    "conic-gradient(from 270deg,#9955b6 " +
                    fraction * 180 +
                    "deg,var(--track) 0)",
                }}
              />
              <b>
                {limit > 0 ? Math.round((100 * used) / limit) + "%" : "Off"}
              </b>
            </div>
            <div>
              <strong>
                {used.toLocaleString()} / {limit.toLocaleString()}
              </strong>
              <p>Requests used</p>
              <small>
                {Math.max(0, limit - used).toLocaleString()} remaining
              </small>
            </div>
          </div>
        </Link>
      </div>
      <div className="controlBox recentControl">
        <h2>
          <History />
          <Link to={panels["Audit log"]}>Recent activity ↗</Link>
        </h2>
        {events(s.events.slice(0, 4)) || (
          <p>No recent activity visible to this account.</p>
        )}
      </div>
    </div>
  );
}
