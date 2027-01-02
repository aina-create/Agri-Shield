import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import "./App.css";
import Login from "./login";
import MonitoringMap from "./components/MonitoringMap";
import PrivateImage from "./components/PrivateImage";
import {
  alertsApi,
  analyticsApi,
  authApi,
  clearToken,
  dashboardApi,
  detectionsApi,
  devicesApi,
  farmsApi,
  getAlertsWebSocketUrl,
  getToken,
  identifyApi,
  mapApi,
  reportsApi,
} from "./api/client";

const SCIENTIFIC_NAMES = {
  elephant: "Elephas maximus",
  "wild boar": "Sus scrofa",
  monkey: "Macaca radiata",
  deer: "Axis axis",
};

function titleCase(value = "") {
  return String(value)
    .split(" ")
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function formatIst(isoString) {
  if (!isoString) return "—";
  try {
    return (
      new Intl.DateTimeFormat("en-IN", {
        timeZone: "Asia/Kolkata",
        dateStyle: "medium",
        timeStyle: "short",
      }).format(new Date(isoString)) + " IST"
    );
  } catch {
    return isoString;
  }
}

function Icon({ children, className = "" }) {
  return (
    <span className={`icon ${className}`} aria-hidden="true">
      {children}
    </span>
  );
}

function Sidebar({ active, setActive, alertBadge }) {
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
            className={`nav-link ${active === label ? "selected" : ""}`}
            onClick={() => setActive(label)}
          >
            <Icon>{symbol}</Icon>
            <span>{label}</span>
            {label === "Alerts" && alertBadge > 0 && (
              <b className="nav-count">{alertBadge > 99 ? "99+" : alertBadge}</b>
            )}
          </button>
        ))}
      </nav>

      <div className="sidebar-landscape">
        <div className="tree t1" />
        <div className="tree t2" />
        <div className="animal-silhouette">🐄 🐐 🐑</div>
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
        color={tone === "blue" ? "blue" : tone === "red" ? "red" : "green"}
      />
    </article>
  );
}

function ActivityTrendChart({ analytics }) {
  const data = (analytics?.by_day || []).map((row) => ({
    label: row.date.slice(5),
    detections: row.count,
    alerts: row.alert_count,
  }));

  return (
    <section className="panel trend-panel">
      <div className="panel-heading">
        <h3>
          <Icon>▥</Icon> Wildlife Activity Trend
        </h3>
        <div className="legend">
          <span>
            <i className="dot blue-dot" /> Detections
          </span>
          <span>
            <i className="dot green-dot" /> Alerts
          </span>
        </div>
      </div>

      {data.length === 0 ? (
        <div className="empty-state">
          No activity recorded yet in the last {analytics?.days || 30} days.
        </div>
      ) : (
        <div style={{ width: "100%", height: 180 }}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 8, right: 12, left: -18, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#dfe5e9" />
              <XAxis dataKey="label" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Area
                type="monotone"
                dataKey="detections"
                stroke="#1687e8"
                fill="#e0f1ff"
                strokeWidth={2.5}
              />
              <Area
                type="monotone"
                dataKey="alerts"
                stroke="#12863d"
                fill="#dcfce7"
                strokeWidth={2.5}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [authChecking, setAuthChecking] = useState(() => Boolean(getToken()));
  const [active, setActive] = useState("Dashboard");
  const [query, setQuery] = useState("");

  // Backend data state
  const [summary, setSummary] = useState(null);
  const [mapData, setMapData] = useState({ type: "FeatureCollection", features: [] });
  const [analytics, setAnalytics] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [detections, setDetections] = useState([]);
  const [farms, setFarms] = useState([]);
  const [devices, setDevices] = useState([]);
  const [loadingData, setLoadingData] = useState(false);
  const [bannerError, setBannerError] = useState("");
  const [bannerSuccess, setBannerSuccess] = useState("");

  // Filters
  const [alertFilter, setAlertFilter] = useState("all");
  const [speciesFilter, setSpeciesFilter] = useState("");
  const [mockFilter, setMockFilter] = useState("");

  // WebSocket live state
  const [wsStatus, setWsStatus] = useState("connecting");
  const [toast, setToast] = useState(null);
  const toastTimerRef = useRef(null);

  // Identify Animal modal state
  const [showIdentify, setShowIdentify] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [fileName, setFileName] = useState("");
  const [identifying, setIdentifying] = useState(false);
  const [identifyResult, setIdentifyResult] = useState(null);
  const [identifyError, setIdentifyError] = useState("");

  // Settings form state
  const [newFarmName, setNewFarmName] = useState("");
  const [newFarmLat, setNewFarmLat] = useState("10.0175");
  const [newFarmLon, setNewFarmLon] = useState("76.2680");
  const [newDeviceName, setNewDeviceName] = useState("");
  const [newDeviceFarmId, setNewDeviceFarmId] = useState("");
  const [newDeviceLat, setNewDeviceLat] = useState("10.0195");
  const [newDeviceLon, setNewDeviceLon] = useState("76.2675");
  const [createdApiKey, setCreatedApiKey] = useState("");

  const handleLogout = useCallback(() => {
    clearToken();
    setUser(null);
    setSummary(null);
    setMapData({ type: "FeatureCollection", features: [] });
    setAnalytics(null);
    setAlerts([]);
    setDetections([]);
    setFarms([]);
    setDevices([]);
    setToast(null);
    setBannerError("");
    setBannerSuccess("");
  }, []);

  // Validate saved JWT on startup
  useEffect(() => {
    const token = getToken();
    if (!token) {
      return undefined;
    }

    let cancelled = false;
    authApi
      .me()
      .then((profile) => {
        if (!cancelled) setUser(profile);
      })
      .catch(() => {
        clearToken();
        if (!cancelled) setUser(null);
      })
      .finally(() => {
        if (!cancelled) setAuthChecking(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const loadAllData = useCallback(async () => {
    if (!user) return;
    setLoadingData(true);
    setBannerError("");
    try {
      const [
        summaryRes,
        mapRes,
        analyticsRes,
        alertsRes,
        detectionsRes,
        farmsRes,
        devicesRes,
      ] = await Promise.all([
        dashboardApi.summary(),
        mapApi.geojson({ limit: 200 }),
        analyticsApi.get({ days: 30 }),
        alertsApi.list({ page_size: 50 }),
        detectionsApi.list({ page_size: 50 }),
        farmsApi.list(),
        devicesApi.list(),
      ]);

      setSummary(summaryRes);
      setMapData(mapRes);
      setAnalytics(analyticsRes);
      setAlerts(alertsRes.items || []);
      setDetections(detectionsRes.items || []);
      setFarms(farmsRes || []);
      setDevices(devicesRes || []);
      if (farmsRes?.length && !newDeviceFarmId) {
        setNewDeviceFarmId(String(farmsRes[0].id));
      }
    } catch (err) {
      if (err.status === 401) {
        handleLogout();
        return;
      }
      setBannerError(err.message || "Unable to load monitoring data.");
    } finally {
      setLoadingData(false);
    }
  }, [user, handleLogout, newDeviceFarmId]);

  useEffect(() => {
    if (!user) return undefined;
    const timer = window.setTimeout(() => {
      loadAllData();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [user, loadAllData]);

  // Live alerts WebSocket with auto-reconnect
  useEffect(() => {
    if (!user) return undefined;

    let closedByUser = false;
    let socket = null;
    let retryTimer = null;

    function connect() {
      const wsUrl = getAlertsWebSocketUrl();
      if (!wsUrl) return;

      setWsStatus("connecting");
      socket = new WebSocket(wsUrl);

      socket.onopen = () => {
        setWsStatus("live");
      };

      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          if (payload.type === "alert.created" && payload.alert) {
            const incoming = payload.alert;
            setToast({
              title: `${titleCase(incoming.species)} alert (${incoming.threat_level})`,
              message: incoming.message,
              isMock: incoming.is_mock,
            });
            window.clearTimeout(toastTimerRef.current);
            toastTimerRef.current = window.setTimeout(() => setToast(null), 8000);
            loadAllData();
          } else if (payload.type === "alert.updated") {
            loadAllData();
          }
        } catch {
          // Ignore malformed WS frames.
        }
      };

      socket.onclose = () => {
        setWsStatus("connecting");
        if (!closedByUser) {
          retryTimer = window.setTimeout(connect, 4000);
        }
      };

      socket.onerror = () => {
        socket?.close();
      };
    }

    connect();

    return () => {
      closedByUser = true;
      window.clearTimeout(retryTimer);
      window.clearTimeout(toastTimerRef.current);
      socket?.close();
    };
  }, [user, loadAllData]);

  // Revoke identify preview URL when changed or unmounted
  useEffect(() => {
    return () => {
      if (preview) {
        URL.revokeObjectURL(preview);
      }
    };
  }, [preview]);

  function openIdentifyModal() {
    setIdentifyError("");
    setIdentifyResult(null);
    setShowIdentify(true);
  }

  function closeIdentifyModal() {
    setShowIdentify(false);
    setIdentifyError("");
  }

  function handleFile(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    if (preview) URL.revokeObjectURL(preview);
    setSelectedFile(file);
    setFileName(file.name);
    setPreview(URL.createObjectURL(file));
    setIdentifyResult(null);
    setIdentifyError("");
  }

  async function handleIdentifySubmit() {
    if (!selectedFile) return;
    setIdentifying(true);
    setIdentifyError("");
    setIdentifyResult(null);
    try {
      const result = await identifyApi.identify(selectedFile);
      setIdentifyResult(result);
    } catch (err) {
      setIdentifyError(err.message || "Could not analyze image.");
    } finally {
      setIdentifying(false);
    }
  }

  async function handleAlertAction(alertId, action) {
    setBannerError("");
    try {
      if (action === "acknowledge") {
        await alertsApi.acknowledge(alertId);
      } else {
        await alertsApi.resolve(alertId);
      }
      await loadAllData();
    } catch (err) {
      setBannerError(err.message || `Failed to ${action} alert.`);
    }
  }

  async function handleVerifyDetection(detectionId, status) {
    setBannerError("");
    try {
      await detectionsApi.verify(detectionId, status);
      setBannerSuccess(`Detection marked as ${status}.`);
      await loadAllData();
    } catch (err) {
      setBannerError(err.message || "Failed to update detection verification.");
    }
  }

  async function handleExportCsv() {
    setBannerError("");
    try {
      await reportsApi.downloadCsv({
        species: speciesFilter || undefined,
        is_mock: mockFilter === "" ? undefined : mockFilter === "true",
      });
      setBannerSuccess("CSV report downloaded.");
    } catch (err) {
      setBannerError(err.message || "Failed to export CSV report.");
    }
  }

  async function handleCreateFarm(event) {
    event.preventDefault();
    setBannerError("");
    setBannerSuccess("");
    try {
      const farm = await farmsApi.create({
        name: newFarmName.trim(),
        latitude: newFarmLat ? Number(newFarmLat) : null,
        longitude: newFarmLon ? Number(newFarmLon) : null,
      });
      setNewFarmName("");
      setNewDeviceFarmId(String(farm.id));
      setBannerSuccess(`Farm "${farm.name}" created.`);
      await loadAllData();
    } catch (err) {
      setBannerError(err.message || "Could not create farm.");
    }
  }

  async function handleCreateDevice(event) {
    event.preventDefault();
    setBannerError("");
    setBannerSuccess("");
    setCreatedApiKey("");
    try {
      const device = await devicesApi.create({
        farm_id: Number(newDeviceFarmId),
        name: newDeviceName.trim(),
        latitude: newDeviceLat ? Number(newDeviceLat) : null,
        longitude: newDeviceLon ? Number(newDeviceLon) : null,
      });
      setNewDeviceName("");
      setCreatedApiKey(device.api_key);
      setBannerSuccess(`Device "${device.name}" created. Copy its API key now — it is shown once.`);
      await loadAllData();
    } catch (err) {
      setBannerError(err.message || "Could not create device.");
    }
  }

  const normalizedQuery = query.trim().toLowerCase();

  const filteredAlerts = useMemo(() => {
    return alerts.filter((item) => {
      if (alertFilter !== "all" && item.status !== alertFilter) return false;
      if (mockFilter === "true" && !item.is_mock) return false;
      if (mockFilter === "false" && item.is_mock) return false;
      if (normalizedQuery) {
        const hay = `${item.species} ${item.message} ${item.farm_name || ""} ${item.threat_level}`.toLowerCase();
        if (!hay.includes(normalizedQuery)) return false;
      }
      return true;
    });
  }, [alerts, alertFilter, mockFilter, normalizedQuery]);

  const filteredDetections = useMemo(() => {
    return detections.filter((item) => {
      if (speciesFilter && item.species !== speciesFilter) return false;
      if (mockFilter === "true" && !item.is_mock) return false;
      if (mockFilter === "false" && item.is_mock) return false;
      if (normalizedQuery) {
        const hay = `${item.species} ${item.threat_level} ${item.verification_status}`.toLowerCase();
        if (!hay.includes(normalizedQuery)) return false;
      }
      return true;
    });
  }, [detections, speciesFilter, mockFilter, normalizedQuery]);

  if (authChecking) {
    return <div className="auth-loading">Loading AgriShield...</div>;
  }

  if (!user) {
    return <Login onLogin={(account) => setUser(account)} />;
  }

  const latest = summary?.latest_detection || null;
  const activeAlertCount = summary?.active_alerts ?? 0;
  const onlineDevices = summary?.online_devices ?? 0;
  const totalDevices = summary?.total_devices ?? 0;

  return (
    <div className="app-shell">
      <Sidebar
        active={active}
        setActive={setActive}
        alertBadge={activeAlertCount}
      />

      <main className="main-content">
        <header className="topbar">
          <div className="search-box">
            <Icon>⌕</Icon>
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search species, alerts, farms..."
            />
          </div>

          <div className="top-actions">
            <span className={`ws-pill ${wsStatus === "live" ? "live" : "connecting"}`}>
              ● {wsStatus === "live" ? "Live" : "Syncing"}
            </span>
            <button
              className="notification"
              onClick={() => setActive("Alerts")}
              title="View alerts"
            >
              ♟<b>{activeAlertCount}</b>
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

        {bannerError && (
          <div className="inline-banner error" role="alert">
            <span>{bannerError}</span>
            <button className="mini-btn" onClick={() => setBannerError("")}>
              Dismiss
            </button>
          </div>
        )}
        {bannerSuccess && (
          <div className="inline-banner success" role="status">
            <span>{bannerSuccess}</span>
            <button className="mini-btn" onClick={() => setBannerSuccess("")}>
              Dismiss
            </button>
          </div>
        )}

        <section className="stats-grid">
          <StatCard
            symbol="🐾"
            value={summary?.total_detections ?? 0}
            label="Total Detections"
            tone="green"
          />
          <StatCard
            symbol="✓"
            value={`${onlineDevices}/${totalDevices}`}
            label="Devices Online"
            tone="green"
          />
          <StatCard
            symbol="!"
            value={activeAlertCount}
            label="Active Alerts"
            tone="red"
          />
          <StatCard
            symbol="🧪"
            value={summary?.mock_detections ?? 0}
            label="Simulated (Mock)"
            tone="blue"
          />
        </section>

        {active === "Dashboard" && (
          <>
            <section className="middle-grid">
              <section className="panel identification-panel">
                <div className="panel-heading">
                  <h3>
                    <Icon>🐾</Icon> Species Identification
                  </h3>
                  <button
                    className="text-button"
                    onClick={() => setActive("Species Identification")}
                  >
                    View More →
                  </button>
                </div>

                {!latest ? (
                  <div className="empty-state">
                    {loadingData
                      ? "Loading latest detection..."
                      : "No detections yet. Upload a photo or run the Pi simulator."}
                  </div>
                ) : (
                  <div className="identification-content">
                    <PrivateImage
                      className="deer-photo"
                      imageUrl={latest.image_url}
                      alt={titleCase(latest.species)}
                      fallbackText={
                        latest.is_mock
                          ? "Simulated capture (no image file)"
                          : "Image unavailable"
                      }
                    />

                    <div className="species-info">
                      <div className="species-title">
                        <span className="success-check">✓</span>
                        <div>
                          <h2>
                            {titleCase(latest.species)}{" "}
                            {latest.is_mock && <span className="mock-pill">MOCK</span>}
                          </h2>
                          {SCIENTIFIC_NAMES[latest.species] && (
                            <em>({SCIENTIFIC_NAMES[latest.species]})</em>
                          )}
                        </div>
                      </div>

                      <span className="confidence">
                        Confidence: {(latest.confidence * 100).toFixed(1)}%
                      </span>

                      <div className="info-note">
                        Threat: <strong>{titleCase(latest.threat_level)}</strong> •{" "}
                        {formatIst(latest.detected_at)}
                        <br />
                        Status:{" "}
                        <span className={`status-pill ${latest.verification_status}`}>
                          {titleCase(latest.verification_status)}
                        </span>
                      </div>

                      {latest.verification_status === "pending" && (
                        <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                          <button
                            className="mini-btn primary"
                            onClick={() => handleVerifyDetection(latest.id, "verified")}
                          >
                            Verify
                          </button>
                          <button
                            className="mini-btn danger"
                            onClick={() => handleVerifyDetection(latest.id, "rejected")}
                          >
                            Reject
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </section>

              <section className="panel map-panel">
                <div className="panel-heading">
                  <h3>
                    <Icon>📍</Icon> Animal Monitoring Map
                  </h3>
                  <button className="text-button" onClick={() => setActive("Map View")}>
                    View Map →
                  </button>
                </div>
                <MonitoringMap geojson={mapData} height={235} />
              </section>
            </section>

            <section className="bottom-grid">
              <section className="panel alerts-panel">
                <div className="panel-heading">
                  <h3>
                    <Icon className="red-icon">♟</Icon> Recent Alerts
                  </h3>
                  <button className="text-button" onClick={() => setActive("Alerts")}>
                    View All →
                  </button>
                </div>

                {(summary?.recent_alerts || []).length === 0 ? (
                  <div className="empty-state">No alerts yet.</div>
                ) : (
                  (summary?.recent_alerts || []).slice(0, 3).map((item) => (
                    <div className="alert-row" key={item.id}>
                      <PrivateImage
                        className="alert-row-thumb"
                        imageUrl={item.image_url}
                        alt={titleCase(item.species)}
                        fallbackText={item.is_mock ? "MOCK" : "IMG"}
                      />

                      <div className="alert-copy">
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          <span className={`alert-level ${item.threat_level}`}>
                            {titleCase(item.threat_level)}
                          </span>
                          {item.is_mock && <span className="mock-pill">MOCK</span>}
                        </div>
                        <strong>{titleCase(item.species)}</strong>
                        <small>
                          {item.farm_name || "Farm"} • {formatIst(item.created_at)}
                        </small>
                      </div>

                      <div className="alert-actions">
                        {item.status === "new" && (
                          <button
                            className="mini-btn"
                            onClick={() => handleAlertAction(item.id, "acknowledge")}
                          >
                            Ack
                          </button>
                        )}
                        {item.status !== "resolved" && (
                          <button
                            className="mini-btn primary"
                            onClick={() => handleAlertAction(item.id, "resolve")}
                          >
                            Resolve
                          </button>
                        )}
                      </div>
                    </div>
                  ))
                )}
              </section>

              <ActivityTrendChart analytics={analytics} />

              <section className="panel quick-panel">
                <div className="panel-heading">
                  <h3>
                    <Icon>⚡</Icon> Quick Actions
                  </h3>
                </div>

                <div className="quick-grid">
                  <button
                    className="quick-action green-action"
                    onClick={openIdentifyModal}
                  >
                    <b>📷</b>
                    <span>
                      Identify
                      <br />
                      Animal
                    </span>
                  </button>

                  <button
                    className="quick-action blue-action"
                    onClick={() => setActive("Animal Monitor")}
                  >
                    <b>▥</b>
                    <span>
                      Check
                      <br />
                      Animal Stats
                    </span>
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
                    onClick={handleExportCsv}
                  >
                    <b>▤</b>
                    <span>
                      Export
                      <br />
                      CSV Report
                    </span>
                  </button>
                </div>
              </section>
            </section>
          </>
        )}

        {(active === "Species Identification" || active === "Animal Monitor") && (
          <section className="view-stack">
            <div className="panel">
              <div className="panel-heading">
                <h3>
                  <Icon>🐾</Icon> Detection History
                </h3>
                <div className="filter-bar">
                  <select
                    value={speciesFilter}
                    onChange={(e) => setSpeciesFilter(e.target.value)}
                  >
                    <option value="">All species</option>
                    <option value="elephant">Elephant</option>
                    <option value="wild boar">Wild Boar</option>
                    <option value="monkey">Monkey</option>
                    <option value="deer">Deer</option>
                    <option value="no target animal detected">No target detected</option>
                  </select>
                  <select
                    value={mockFilter}
                    onChange={(e) => setMockFilter(e.target.value)}
                  >
                    <option value="">Real + Simulated</option>
                    <option value="false">Real only</option>
                    <option value="true">Simulated (Mock)</option>
                  </select>
                  <button className="mini-btn primary" onClick={openIdentifyModal}>
                    Identify Animal
                  </button>
                </div>
              </div>

              {filteredDetections.length === 0 ? (
                <div className="empty-state">No detections match your filters.</div>
              ) : (
                <div className="data-table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Image</th>
                        <th>Species</th>
                        <th>Confidence</th>
                        <th>Threat</th>
                        <th>Source</th>
                        <th>Detected (IST)</th>
                        <th>Verification</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredDetections.map((det) => (
                        <tr key={det.id}>
                          <td>
                            <PrivateImage
                              className="table-thumb"
                              imageUrl={det.image_url}
                              alt={titleCase(det.species)}
                              fallbackText={det.is_mock ? "MOCK" : "—"}
                            />
                          </td>
                          <td>
                            <strong>{titleCase(det.species)}</strong>
                          </td>
                          <td>{(det.confidence * 100).toFixed(1)}%</td>
                          <td>
                            <span className={`status-pill ${det.threat_level}`}>
                              {titleCase(det.threat_level)}
                            </span>
                          </td>
                          <td>
                            {det.is_mock ? (
                              <span className="mock-pill">MOCK</span>
                            ) : (
                              <span className="status-pill verified">Real AI</span>
                            )}
                          </td>
                          <td>{formatIst(det.detected_at)}</td>
                          <td>
                            <span className={`status-pill ${det.verification_status}`}>
                              {titleCase(det.verification_status)}
                            </span>
                          </td>
                          <td>
                            <div style={{ display: "flex", gap: 6 }}>
                              <button
                                className="mini-btn primary"
                                onClick={() => handleVerifyDetection(det.id, "verified")}
                              >
                                Verify
                              </button>
                              <button
                                className="mini-btn danger"
                                onClick={() => handleVerifyDetection(det.id, "rejected")}
                              >
                                Reject
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </section>
        )}

        {active === "Map View" && (
          <section className="view-stack">
            <div className="panel">
              <div className="panel-heading">
                <h3>
                  <Icon>📍</Icon> Live GIS Wildlife Map
                </h3>
                <button className="mini-btn" onClick={loadAllData}>
                  Refresh Map
                </button>
              </div>
              <MonitoringMap geojson={mapData} height={500} />
            </div>
          </section>
        )}

        {active === "Alerts" && (
          <section className="view-stack">
            <div className="panel">
              <div className="panel-heading">
                <h3>
                  <Icon className="red-icon">♟</Icon> Alerts Queue
                </h3>
                <div className="filter-bar">
                  <select
                    value={alertFilter}
                    onChange={(e) => setAlertFilter(e.target.value)}
                  >
                    <option value="all">All statuses</option>
                    <option value="new">New</option>
                    <option value="acknowledged">Acknowledged</option>
                    <option value="resolved">Resolved</option>
                  </select>
                  <select
                    value={mockFilter}
                    onChange={(e) => setMockFilter(e.target.value)}
                  >
                    <option value="">Real + Simulated</option>
                    <option value="false">Real only</option>
                    <option value="true">Simulated (Mock)</option>
                  </select>
                </div>
              </div>

              {filteredAlerts.length === 0 ? (
                <div className="empty-state">No alerts match your filters.</div>
              ) : (
                filteredAlerts.map((item) => (
                  <div className="alert-row" key={item.id}>
                    <PrivateImage
                      className="alert-row-thumb"
                      imageUrl={item.image_url}
                      alt={titleCase(item.species)}
                      fallbackText={item.is_mock ? "MOCK" : "IMG"}
                    />
                    <div className="alert-copy">
                      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                        <span className={`alert-level ${item.threat_level}`}>
                          {titleCase(item.threat_level)}
                        </span>
                        <span className={`status-pill ${item.status}`}>
                          {titleCase(item.status)}
                        </span>
                        {item.is_mock && <span className="mock-pill">MOCK</span>}
                      </div>
                      <strong>{item.message}</strong>
                      <small>
                        {item.farm_name || "Farm"} • {item.device_name || "Device"} •{" "}
                        {formatIst(item.created_at)}
                      </small>
                    </div>
                    <div className="alert-actions">
                      {item.status === "new" && (
                        <button
                          className="mini-btn"
                          onClick={() => handleAlertAction(item.id, "acknowledge")}
                        >
                          Acknowledge
                        </button>
                      )}
                      {item.status !== "resolved" && (
                        <button
                          className="mini-btn primary"
                          onClick={() => handleAlertAction(item.id, "resolve")}
                        >
                          Resolve
                        </button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </section>
        )}

        {active === "Reports" && (
          <section className="view-stack">
            <div className="panel">
              <div className="panel-heading">
                <h3>
                  <Icon>▤</Icon> Reports & Analytics ({analytics?.timezone || "Asia/Kolkata"})
                </h3>
                <button className="mini-btn primary" onClick={handleExportCsv}>
                  Export CSV
                </button>
              </div>
              <p style={{ margin: "0 0 10px", fontSize: 13, color: "#475569" }}>
                Total detections (last {analytics?.days || 30} days):{" "}
                <strong>{analytics?.total_detections ?? 0}</strong> • Total alerts:{" "}
                <strong>{analytics?.total_alerts ?? 0}</strong>
              </p>
            </div>

            <div className="analytics-grid">
              <div className="panel">
                <div className="panel-heading">
                  <h3>Detections by Species</h3>
                </div>
                {(analytics?.by_species || []).length === 0 ? (
                  <div className="empty-state">No species data yet.</div>
                ) : (
                  <div style={{ width: "100%", height: 240 }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={analytics.by_species}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#dfe5e9" />
                        <XAxis dataKey="species" tick={{ fontSize: 11 }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Bar dataKey="count" fill="#087b3a" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              <div className="panel">
                <div className="panel-heading">
                  <h3>Detections by Hour (IST)</h3>
                </div>
                <div style={{ width: "100%", height: 240 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics?.by_hour || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#dfe5e9" />
                      <XAxis dataKey="hour" tick={{ fontSize: 10 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="count" fill="#1687e8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          </section>
        )}

        {active === "Settings" && (
          <section className="view-stack">
            <div className="settings-grid">
              <div className="panel">
                <div className="panel-heading">
                  <h3>Farms</h3>
                </div>
                <form className="compact-form" onSubmit={handleCreateFarm}>
                  <label>
                    Farm name
                    <input
                      value={newFarmName}
                      onChange={(e) => setNewFarmName(e.target.value)}
                      placeholder="e.g., Green Valley"
                      required
                    />
                  </label>
                  <label>
                    Latitude
                    <input
                      value={newFarmLat}
                      onChange={(e) => setNewFarmLat(e.target.value)}
                      type="number"
                      step="any"
                    />
                  </label>
                  <label>
                    Longitude
                    <input
                      value={newFarmLon}
                      onChange={(e) => setNewFarmLon(e.target.value)}
                      type="number"
                      step="any"
                    />
                  </label>
                  <button type="submit" className="mini-btn primary" style={{ height: 36 }}>
                    Add Farm
                  </button>
                </form>

                <div className="data-table-wrap" style={{ marginTop: 12 }}>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Name</th>
                        <th>Location</th>
                      </tr>
                    </thead>
                    <tbody>
                      {farms.map((farm) => (
                        <tr key={farm.id}>
                          <td><strong>{farm.name}</strong></td>
                          <td>
                            {farm.latitude ?? "—"}, {farm.longitude ?? "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="panel">
                <div className="panel-heading">
                  <h3>Camera Devices</h3>
                </div>
                <form className="compact-form" onSubmit={handleCreateDevice}>
                  <label>
                    Farm
                    <select
                      value={newDeviceFarmId}
                      onChange={(e) => setNewDeviceFarmId(e.target.value)}
                      required
                    >
                      <option value="">Select farm</option>
                      {farms.map((farm) => (
                        <option key={farm.id} value={farm.id}>
                          {farm.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Device name
                    <input
                      value={newDeviceName}
                      onChange={(e) => setNewDeviceName(e.target.value)}
                      placeholder="South Fence Pi"
                      required
                    />
                  </label>
                  <label>
                    Latitude
                    <input
                      value={newDeviceLat}
                      onChange={(e) => setNewDeviceLat(e.target.value)}
                      type="number"
                      step="any"
                    />
                  </label>
                  <label>
                    Longitude
                    <input
                      value={newDeviceLon}
                      onChange={(e) => setNewDeviceLon(e.target.value)}
                      type="number"
                      step="any"
                    />
                  </label>
                  <button
                    type="submit"
                    className="mini-btn primary"
                    style={{ height: 36 }}
                    disabled={!newDeviceFarmId}
                  >
                    Add Device
                  </button>
                </form>

                {createdApiKey && (
                  <div className="api-key-box">
                    <strong>New Device API Key (copy now — shown once):</strong>
                    <div style={{ marginTop: 4 }}>{createdApiKey}</div>
                  </div>
                )}

                <div className="data-table-wrap" style={{ marginTop: 12 }}>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Name</th>
                        <th>Status</th>
                        <th>Last Seen (IST)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {devices.map((device) => (
                        <tr key={device.id}>
                          <td>
                            <strong>{device.name}</strong>
                            <div style={{ fontSize: 11, color: "#64748b" }}>
                              {device.api_key_prefix}...
                            </div>
                          </td>
                          <td>
                            <span
                              className={`status-pill ${device.is_online ? "online" : "offline"}`}
                            >
                              {device.is_online ? "Online" : "Offline"}
                            </span>
                          </td>
                          <td>{formatIst(device.last_seen)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </section>
        )}
      </main>

      {toast && (
        <div className="live-toast" role="alert">
          <div>
            <strong>
              {toast.title}{" "}
              {toast.isMock && <span className="mock-pill">MOCK</span>}
            </strong>
            <div style={{ marginTop: 4, opacity: 0.92 }}>{toast.message}</div>
          </div>
          <button onClick={() => setToast(null)} aria-label="Close alert toast">
            ×
          </button>
        </div>
      )}

      {showIdentify && (
        <div className="modal-backdrop" onClick={closeIdentifyModal}>
          <div className="identify-modal" onClick={(e) => e.stopPropagation()}>
            <button className="modal-close" onClick={closeIdentifyModal}>
              ×
            </button>

            <h2>Identify an Animal</h2>
            <p>
              Upload a clear animal photo to run species identification. This
              preview creates no alert or detection history.
            </p>

            <label className="upload-area">
              <span>📷</span>
              <strong>Choose an image</strong>
              <small>PNG, JPG or WEBP</small>
              <input type="file" accept="image/jpeg,image/png,image/webp" onChange={handleFile} />
            </label>

            {preview && (
              <div className="preview-wrap">
                <img src={preview} alt="Selected animal" />
                <span>{fileName}</span>
              </div>
            )}

            <button
              className="identify-submit"
              disabled={!selectedFile || identifying}
              onClick={handleIdentifySubmit}
            >
              {identifying ? "Analyzing..." : "Identify Animal"}
            </button>

            {identifyError && (
              <p className="login-message login-error" style={{ marginTop: 12 }}>
                {identifyError}
              </p>
            )}

            {identifyResult && (
              <div
                className={`identify-result ${
                  identifyResult.species === "no target animal detected" ? "empty" : ""
                }`}
              >
                <div>
                  <strong>Result:</strong> {titleCase(identifyResult.species)}{" "}
                  {identifyResult.is_mock && <span className="mock-pill">MOCK</span>}
                </div>
                <div>
                  <strong>Confidence:</strong> {(identifyResult.confidence * 100).toFixed(1)}%
                  {" • "}
                  <strong>Count:</strong> {identifyResult.animal_count}
                </div>
                <div>
                  <strong>Threat:</strong> {titleCase(identifyResult.threat_level)}
                  {identifyResult.is_night ? " (Night escalation)" : " (Day)"}
                </div>
                <div>
                  <strong>Detector:</strong> {identifyResult.detector}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
