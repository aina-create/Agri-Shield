import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

const DEFAULT_CENTER = [10.0175, 76.268];
const DEFAULT_ZOOM = 14;

const THREAT_COLORS = {
  critical: "#991b1b",
  high: "#e11d36",
  medium: "#d97706",
  low: "#15803d",
  none: "#64748b",
};

function formatIst(isoString) {
  if (!isoString) return "—";
  try {
    return new Intl.DateTimeFormat("en-IN", {
      timeZone: "Asia/Kolkata",
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date(isoString));
  } catch {
    return isoString;
  }
}

export default function MonitoringMap({ geojson, height = 235 }) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const layerGroupRef = useRef(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return undefined;

    const map = L.map(containerRef.current, {
      center: DEFAULT_CENTER,
      zoom: DEFAULT_ZOOM,
      zoomControl: true,
      scrollWheelZoom: true,
    });

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);

    layerGroupRef.current = L.featureGroup().addTo(map);
    mapRef.current = map;

    // Ensure proper tile sizing inside flex/grid panels.
    const timer = window.setTimeout(() => map.invalidateSize(), 120);

    return () => {
      window.clearTimeout(timer);
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const layerGroup = layerGroupRef.current;
    if (!map || !layerGroup) return;

    layerGroup.clearLayers();
    const features = geojson?.features || [];

    features.forEach((feature) => {
      const props = feature.properties || {};
      const geom = feature.geometry;
      if (!geom) return;

      if (props.feature_type === "farm_boundary") {
        const boundaryLayer = L.geoJSON(geom, {
          style: {
            color: "#15803d",
            weight: 3,
            fillColor: "#8bea36",
            fillOpacity: 0.16,
          },
        });
        boundaryLayer.bindPopup(
          `<strong>${props.name || "Farm Boundary"}</strong>`,
        );
        boundaryLayer.addTo(layerGroup);
        return;
      }

      if (geom.type !== "Point" || !Array.isArray(geom.coordinates)) return;
      const [lng, lat] = geom.coordinates;
      if (typeof lat !== "number" || typeof lng !== "number") return;

      if (props.feature_type === "device") {
        const color = props.is_online ? "#138b43" : "#64748b";
        const marker = L.circleMarker([lat, lng], {
          radius: 8,
          color: "#ffffff",
          weight: 2,
          fillColor: color,
          fillOpacity: 0.95,
        });
        const statusLabel = props.is_online ? "Online" : "Offline";
        marker.bindPopup(
          `<div><strong>${props.name || "Camera Device"}</strong><br/>Status: ${statusLabel}<br/>Last seen: ${formatIst(props.last_seen)}</div>`,
        );
        marker.addTo(layerGroup);
        return;
      }

      if (props.feature_type === "detection") {
        const threat = props.threat_level || "medium";
        const color = THREAT_COLORS[threat] || THREAT_COLORS.medium;
        const marker = L.circleMarker([lat, lng], {
          radius: threat === "critical" ? 10 : 8,
          color: "#ffffff",
          weight: 2.5,
          fillColor: color,
          fillOpacity: 0.92,
        });
        const confPct =
          typeof props.confidence === "number"
            ? `${Math.round(props.confidence * 100)}%`
            : "—";
        const mockBadge = props.is_mock ? " <em>(MOCK)</em>" : "";
        const speciesTitle = (props.species || "unknown")
          .split(" ")
          .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
          .join(" ");
        marker.bindPopup(
          `<div><strong>${speciesTitle}</strong>${mockBadge}<br/>Threat: ${threat}<br/>Confidence: ${confPct}<br/>Time: ${formatIst(props.detected_at)} IST</div>`,
        );
        marker.addTo(layerGroup);
      }
    });

    const bounds = layerGroup.getBounds();
    if (bounds && bounds.isValid()) {
      map.fitBounds(bounds, { padding: [24, 24], maxZoom: 16 });
    } else {
      map.setView(DEFAULT_CENTER, DEFAULT_ZOOM);
    }
    map.invalidateSize();
  }, [geojson, height]);

  return (
    <div
      className="leaflet-map-wrapper"
      style={{ height: `${height}px` }}
      aria-label="AgriShield monitoring map"
    >
      <div ref={containerRef} style={{ width: "100%", height: "100%" }} />
      <div className="map-legend">
        <span><i className="legend-dot dot-critical" /> Critical</span>
        <span><i className="legend-dot dot-high" /> High</span>
        <span><i className="legend-dot dot-medium" /> Medium</span>
        <span><i className="legend-dot dot-device" /> Device</span>
      </div>
    </div>
  );
}
