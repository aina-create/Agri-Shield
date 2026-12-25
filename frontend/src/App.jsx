import { useState } from "react";
import "./App.css";
import Login from "./login";

const animals = {
  deer: "https://images.unsplash.com/photo-1484406566174-9da000fda645?auto=format&fit=crop&w=900&q=85",
  cattle: "https://images.unsplash.com/photo-1516467508483-a7212f36aa6d?auto=format&fit=crop&w=600&q=85",
  boar: "https://images.unsplash.com/photo-1546445317-29f0f3a6b6b8?auto=format&fit=crop&w=600&q=85",
};

const alerts = [
  {
    image: animals.cattle,
    level: "High Priority",
    tone: "high",
    title: "Livestock Health Risk",
    place: "Farm Zone A",
    time: "1 hour ago"
  },
  {
    image: animals.boar,
    level: "Medium",
    tone: "medium",
    title: "Wild Boar Near Farm",
    place: "Border Area",
    time: "3 hours ago"
  },
];

function getStoredUser() {
  try {
    const savedUser =
      window.localStorage.getItem("agrishield_session") ||
      window.sessionStorage.getItem("agrishield_session");

    if (!savedUser) return null;

    const user = JSON.parse(savedUser);

    if (typeof user?.name !== "string" || typeof user?.email !== "string") {
      console.error("The saved AgriShield session is invalid.");
      return null;
    }

    return user;
  } catch (error) {
    console.error("Unable to restore the saved AgriShield session.", error);
    return null;
  }
}

function Icon({ children, className = "" }) {
  return (
    <span className={`icon ${className}`} aria-hidden="true">
      {children}
    </span>
  );
}

function Sidebar({ active, setActive }) {
  const links = [
    ["▦", "Dashboard"],
    ["🐾", "Species Identification"],
    ["⌁", "Animal Monitor"],
    ["●", "Map View"],
    ["♟", "Alerts"],
    ["▤", "Reports"],
    ["⚙", "Settings"],
  ];

  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">
          <span>🐾</span>
          <i>◆</i>
        </div>
        <div className="brand-name">agriShield</div>
        <div className="brand-tag">Monitor • Identify • Protect</div>
      </div>

      <nav>
        {links.map(([symbol, label]) => (
          <button
            key={label}
            className={`nav-link ${
              active === label ? "selected" : ""
            }`}
            onClick={() => setActive(label)}
          >
            <Icon>{symbol}</Icon>
            <span>{label}</span>
            {label === "Alerts" && (
              <b className="nav-count">2</b>
            )}
          </button>
        ))}
      </nav>

      <div className="sidebar-landscape">
        <div className="tree t1" />
        <div className="tree t2" />
        <div className="animal-silhouette">
          🐄 🐐 🐑
        </div>
      </div>

      <div className="sidebar-footer">
        Healthy Animals.
        <br />
        Thriving Ecosystem.
        <div className="leaf-line">━━━━ 🌿 ━━━━</div>
      </div>
    </aside>
  );
}

function Trend({ color = "green" }) {
  return (
    <svg
      className={`sparkline ${color}`}
      viewBox="0 0 100 35"
      preserveAspectRatio="none"
    >
      <path d="M0 28 C12 25 14 14 25 19 S40 30 53 17 S72 20 82 10 S93 12 100 4" />
      <path
        className="spark-fill"
        d="M0 28 C12 25 14 14 25 19 S40 30 53 17 S72 20 82 10 S93 12 100 4 L100 35 L0 35Z"
      />
    </svg>
  );
}

function StatCard({ symbol, value, label, tone }) {
  return (
    <article className="stat-card">
      <div className={`stat-icon ${tone}`}>{symbol}</div>
      <div className="stat-copy">
        <strong>{value}</strong>
        <span>{label}</span>
      </div>
      <Trend
        color={
          tone === "blue"
            ? "blue"
            : tone === "red"
            ? "red"
            : "green"
        }
      />
    </article>
  );
}

function MonitoringMap() {
  return (
    <section className="panel map-panel">
      <div className="panel-heading">
        <h3>
          <Icon>📍</Icon> Animal Monitoring Map
        </h3>
        <button className="text-button">View Map →</button>
      </div>

      <div className="map-image">
        <div className="map-shade" />
        <div className="map-boundary" />

        <div className="map-controls">
          <button>＋</button>
          <button>－</button>
        </div>

        <span className="map-pin pin-one">🐄</span>
        <span className="map-pin pin-two">🐄</span>
        <span className="map-pin pin-three">🐎</span>
        <span className="map-pin pin-four">🐄</span>
        <span className="map-pin pin-alert">!</span>

        <div className="map-legend">
          <span>🐄 Wildlife</span>
          <span>🐎 Livestock</span>
          <span>🔺 Alert</span>
        </div>
      </div>
    </section>
  );
}

function HealthChart() {
  return (
    <section className="panel trend-panel">
      <div className="panel-heading">
        <h3>
          <Icon>▥</Icon> Animal Health Trend
        </h3>

        <div className="legend">
          <span>
            <i className="dot blue-dot" /> Livestock
          </span>
          <span>
            <i className="dot green-dot" /> Wildlife
          </span>
        </div>
      </div>

      <div className="chart">
        <div className="y-labels">
          <span>100%</span>
          <span>75%</span>
          <span>50%</span>
          <span>25%</span>
          <span>0%</span>
        </div>

        <svg
          viewBox="0 0 520 190"
          preserveAspectRatio="none"
          className="chart-svg"
        >
          {[15, 55, 95, 135, 175].map((y) => (
            <line
              key={y}
              x1="0"
              y1={y}
              x2="520"
              y2={y}
              className="gridline"
            />
          ))}

          {[0, 86, 172, 258, 344, 430, 516].map((x) => (
            <line
              key={x}
              x1={x}
              y1="15"
              x2={x}
              y2="175"
              className="gridline"
            />
          ))}

          <path
            d="M0 95 L86 70 L172 58 L258 45 L344 42 L430 35 L516 25 L516 175 L0 175Z"
            className="area-blue"
          />

          <path
            d="M0 110 L86 95 L172 82 L258 68 L344 61 L430 52 L516 40"
            className="line-green"
          />

          <path
            d="M0 95 L86 70 L172 58 L258 45 L344 42 L430 35 L516 25"
            className="line-blue"
          />

          {[[0, 95], [86, 70], [172, 58], [258, 45], [344, 42], [430, 35], [516, 25]].map(
            ([x, y]) => (
              <circle
                key={`${x}-${y}`}
                cx={x}
                cy={y}
                r="4.5"
                className="point-blue"
              />
            )
          )}

          {[[0, 110], [86, 95], [172, 82], [258, 68], [344, 61], [430, 52], [516, 40]].map(
            ([x, y]) => (
              <circle
                key={`${x}-${y}`}
                cx={x}
                cy={y}
                r="4.5"
                className="point-green"
              />
            )
          )}
        </svg>

        <div className="x-labels">
          <span>Mon</span>
          <span>Tue</span>
          <span>Wed</span>
          <span>Thu</span>
          <span>Fri</span>
          <span>Sat</span>
          <span>Sun</span>
        </div>

        <div className="chart-tag tag-blue">96%</div>
        <div className="chart-tag tag-green">92%</div>
      </div>
    </section>
  );
}

export default function App() {
  const [user, setUser] = useState(getStoredUser);
  const [active, setActive] = useState("Dashboard");
  const [query, setQuery] = useState("");
  const [showIdentify, setShowIdentify] = useState(false);
  const [preview, setPreview] = useState("");
  const [fileName, setFileName] = useState("");

  function handleFile(event) {
    const file = event.target.files?.[0];

    if (!file) return;

    setFileName(file.name);
    setPreview(URL.createObjectURL(file));
  }

  function handleLogin(account) {
    const targetStorage = account.remember
      ? window.localStorage
      : window.sessionStorage;
    const otherStorage = account.remember
      ? window.sessionStorage
      : window.localStorage;
    const savedUser = JSON.stringify({
      name: account.name,
      email: account.email,
    });

    otherStorage.removeItem("agrishield_session");
    targetStorage.setItem("agrishield_session", savedUser);
    setUser({ name: account.name, email: account.email });
  }

  function handleLogout() {
    try {
      window.localStorage.removeItem("agrishield_session");
      window.sessionStorage.removeItem("agrishield_session");
    } catch (error) {
      console.error("Unable to clear the saved AgriShield session.", error);
    }

    setUser(null);
  }

  if (!user) {
    return <Login onLogin={handleLogin} />;
  }

  return (
    <div className="app-shell">
      <Sidebar active={active} setActive={setActive} />

      <main className="main-content">
        <header className="topbar">
          <div className="search-box">
            <Icon>⌕</Icon>
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search animals, regions..."
            />
          </div>

          <div className="top-actions">
            <button className="notification">
              ♟<b>2</b>
            </button>
            <div className="avatar">
              {user.name
                .split(/\s+/)
                .slice(0, 2)
                .map((part) => part[0])
                .join("")
                .toUpperCase()}
            </div>
            <span className="account-label">{user.name}</span>
            <button className="logout-button" onClick={handleLogout}>
              Sign out
            </button>
          </div>
        </header>

        <section className="welcome-banner">
          <div className="welcome-paw">🐾</div>
          <div>
            <h1>Welcome, {user.name.split(/\s+/)[0]}!</h1>
            <p>
              Let's ensure the safety and well-being of our animals.
            </p>
          </div>
        </section>

        <section className="stats-grid">
          <StatCard symbol="🐾" value="245" label="Animals Monitored" tone="green" />
          <StatCard symbol="✓" value="96%" label="Animal Health" tone="green" />
          <StatCard symbol="!" value="2" label="Active Alerts" tone="red" />
          <StatCard symbol="♨" value="27°C" label="Environment" tone="blue" />
        </section>

        <section className="middle-grid">
          <section className="panel identification-panel">
            <div className="panel-heading">
              <h3>
                <Icon>🐾</Icon> Species Identification
              </h3>
              <button className="text-button">View More →</button>
            </div>

            <div className="identification-content">
              <img
                className="deer-photo"
                src={animals.deer}
                alt="Spotted deer in green woodland"
              />

              <div className="species-info">
                <div className="species-title">
                  <span className="success-check">✓</span>
                  <div>
                    <h2>Spotted Deer</h2>
                    <em>(Axis axis)</em>
                  </div>
                </div>

                <span className="confidence">
                  Confidence: 98.4%
                </span>

                <div className="info-note">
                  ⓘ A healthy adult deer commonly found in forests.
                </div>
              </div>
            </div>
          </section>

          <MonitoringMap />
        </section>

        <section className="bottom-grid">
          <section className="panel alerts-panel">
            <div className="panel-heading">
              <h3>
                <Icon className="red-icon">♟</Icon> Recent Alerts
              </h3>
              <button className="text-button">View All →</button>
            </div>

            {alerts.map((item) => (
              <div className="alert-row" key={item.title}>
                <img src={item.image} alt="" />

                <div className="alert-copy">
                  <span className={`alert-level ${item.tone}`}>
                    {item.level}
                  </span>
                  <strong>{item.title}</strong>
                  <small>
                    {item.place} • {item.time}
                  </small>
                </div>

                <span className="chevron">›</span>
              </div>
            ))}
          </section>

          <HealthChart />

          <section className="panel quick-panel">
            <div className="panel-heading">
              <h3>
                <Icon>⚡</Icon> Quick Actions
              </h3>
            </div>

            <div className="quick-grid">
              <button
                className="quick-action green-action"
                onClick={() => setShowIdentify(true)}
              >
                <b>📷</b>
                <span>Identify<br />Animal</span>
              </button>

              <button
                className="quick-action blue-action"
                onClick={() => setActive("Animal Monitor")}
              >
                <b>▥</b>
                <span>Check<br />Animal Stats</span>
              </button>

              <button
                className="quick-action purple-action"
                onClick={() => setActive("Map View")}
              >
                <b>📍</b>
                <span>View on Map</span>
              </button>

              <button
                className="quick-action green-action"
                onClick={() => setActive("Reports")}
              >
                <b>▤</b>
                <span>Generate<br />Report</span>
              </button>
            </div>
          </section>
        </section>
      </main>

      {showIdentify && (
        <div
          className="modal-backdrop"
          onClick={() => setShowIdentify(false)}
        >
          <div
            className="identify-modal"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              className="modal-close"
              onClick={() => setShowIdentify(false)}
            >
              ×
            </button>

            <h2>Identify an Animal</h2>
            <p>
              Upload a clear animal photo to begin species identification.
            </p>

            <label className="upload-area">
              <span>📷</span>
              <strong>Choose an image</strong>
              <small>PNG, JPG or WEBP</small>
              <input
                type="file"
                accept="image/*"
                onChange={handleFile}
              />
            </label>

            {preview && (
              <div className="preview-wrap">
                <img src={preview} alt="Selected animal" />
                <span>{fileName}</span>
              </div>
            )}

            <button
              className="identify-submit"
              disabled={!preview}
              onClick={() =>
                alert(
                  "Image selected. Connect your animal-identification API to run the prediction."
                )
              }
            >
              Continue
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
