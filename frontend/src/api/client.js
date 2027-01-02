const TOKEN_KEY = "agrishield_token";
const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(message, status, data = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

export function getToken() {
  try {
    return (
      window.localStorage.getItem(TOKEN_KEY) ||
      window.sessionStorage.getItem(TOKEN_KEY) ||
      ""
    );
  } catch {
    return "";
  }
}

export function saveToken(token, remember = false) {
  const target = remember ? window.localStorage : window.sessionStorage;
  const other = remember ? window.sessionStorage : window.localStorage;
  other.removeItem(TOKEN_KEY);
  target.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  try {
    window.localStorage.removeItem(TOKEN_KEY);
    window.sessionStorage.removeItem(TOKEN_KEY);
    // Clean up any legacy demo session keys from the old prototype.
    window.localStorage.removeItem("agrishield_session");
    window.sessionStorage.removeItem("agrishield_session");
  } catch {
    // Ignore storage errors when clearing session.
  }
}

function buildQuery(params = {}) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === "") return;
    search.set(key, String(value));
  });
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

function formatErrorDetail(data, fallback) {
  if (!data) return fallback;
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail) && data.detail.length > 0) {
    return data.detail.map((item) => item.msg || String(item)).join("; ");
  }
  return fallback;
}

export async function apiFetch(path, options = {}) {
  const token = getToken();
  const isFormData = options.body instanceof FormData;
  const headers = {
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...(options.headers || {}),
  };

  if (token && !headers.Authorization) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (options.rawResponse) {
    if (!response.ok) {
      let data;
      try {
        data = await response.json();
      } catch {
        data = null;
      }
      throw new ApiError(
        formatErrorDetail(data, `Request failed (${response.status})`),
        response.status,
        data,
      );
    }
    return response;
  }

  let data = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    try {
      data = await response.json();
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    throw new ApiError(
      formatErrorDetail(data, `Request failed (${response.status})`),
      response.status,
      data,
    );
  }

  return data;
}

export const authApi = {
  register(payload) {
    return apiFetch("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  login(payload) {
    return apiFetch("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  me() {
    return apiFetch("/api/auth/me");
  },
};

export const dashboardApi = {
  summary(farmId) {
    return apiFetch(`/api/dashboard/summary${buildQuery({ farm_id: farmId })}`);
  },
};

export const farmsApi = {
  list() {
    return apiFetch("/api/farms");
  },
  create(payload) {
    return apiFetch("/api/farms", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  update(farmId, payload) {
    return apiFetch(`/api/farms/${farmId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },
};

export const devicesApi = {
  list(farmId) {
    return apiFetch(`/api/devices${buildQuery({ farm_id: farmId })}`);
  },
  create(payload) {
    return apiFetch("/api/devices", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  update(deviceId, payload) {
    return apiFetch(`/api/devices/${deviceId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },
};

export const detectionsApi = {
  list(params = {}) {
    return apiFetch(`/api/detections${buildQuery(params)}`);
  },
  verify(detectionId, status) {
    return apiFetch(`/api/detections/${detectionId}/verify`, {
      method: "POST",
      body: JSON.stringify({ status }),
    });
  },
  async fetchImageBlob(imageUrl) {
    const response = await apiFetch(imageUrl, { rawResponse: true });
    return response.blob();
  },
};

export const alertsApi = {
  list(params = {}) {
    return apiFetch(`/api/alerts${buildQuery(params)}`);
  },
  acknowledge(alertId) {
    return apiFetch(`/api/alerts/${alertId}/acknowledge`, { method: "POST" });
  },
  resolve(alertId) {
    return apiFetch(`/api/alerts/${alertId}/resolve`, { method: "POST" });
  },
};

export const mapApi = {
  geojson(params = {}) {
    return apiFetch(`/api/map${buildQuery(params)}`);
  },
};

export const analyticsApi = {
  get(params = {}) {
    return apiFetch(`/api/analytics${buildQuery(params)}`);
  },
};

export const reportsApi = {
  async downloadCsv(params = {}) {
    const response = await apiFetch(`/api/reports/export${buildQuery(params)}`, {
      rawResponse: true,
    });
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "agrishield_detections_report.csv";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },
};

export const identifyApi = {
  identify(file) {
    const formData = new FormData();
    formData.append("image", file);
    return apiFetch("/api/identify", {
      method: "POST",
      body: formData,
    });
  },
};

export function getAlertsWebSocketUrl() {
  const token = getToken();
  if (!token) return null;

  let wsBase;
  if (API_BASE) {
    wsBase = API_BASE.replace(/^http/i, "ws");
  } else {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    wsBase = `${protocol}//${window.location.host}`;
  }
  return `${wsBase}/api/ws/alerts?token=${encodeURIComponent(token)}`;
}
