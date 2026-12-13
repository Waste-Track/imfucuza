import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef } from "react";
import type { TrackingView } from "../lib/types";

const dot = (fill: string, radius: number): L.CircleMarkerOptions => ({
  radius,
  color: "#fff",
  weight: 3,
  fillColor: fill,
  fillOpacity: 1,
});

// A small, label-less marker for the other riders in the area.
const faint: L.CircleMarkerOptions = {
  radius: 5,
  color: "#fff",
  weight: 1,
  fillColor: "#8a8f98",
  fillOpacity: 0.9,
};

/** The household (green) and, once assigned, their rider (amber). While a rider
 * is being found it shows the search radius and the nearby riders as grey dots. */
export function TrackingMap({ t, height = 260 }: { t: TrackingView; height?: number }) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const layer = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!box.current) return;
    const m = L.map(box.current, { zoomControl: false, attributionControl: true }).setView(
      [t.pickup.lat, t.pickup.lng],
      15,
    );
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "© OpenStreetMap",
    }).addTo(m);
    map.current = m;
    layer.current = L.layerGroup().addTo(m);
    return () => {
      m.remove();
      map.current = layer.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Redraw only when a point moves, not on every poll.
  const key = JSON.stringify([t.pickup, t.rider?.lat, t.rider?.lng, t.riders_nearby, t.radius_m]);
  useEffect(() => {
    const m = map.current;
    const group = layer.current;
    if (!m || !group) return;
    group.clearLayers();
    const home: L.LatLngTuple = [t.pickup.lat, t.pickup.lng];
    const points: L.LatLngTuple[] = [home];

    if (t.rider) {
      const at: L.LatLngTuple = [t.rider.lat, t.rider.lng];
      L.circleMarker(at, dot("#F2B33D", 9))
        .bindTooltip(`${t.rider.name ?? "Your rider"} · ~${t.rider.eta_minutes} min`)
        .addTo(group);
      L.polyline([home, at], { color: "#1F6B45", weight: 2, opacity: 0.5, dashArray: "6 6" }).addTo(
        group,
      );
      points.push(at);
    } else {
      L.circle(home, { radius: t.radius_m, color: "#1F6B45", weight: 1, fillOpacity: 0.05 }).addTo(
        group,
      );
      for (const r of t.riders_nearby) {
        L.circleMarker([r.lat, r.lng], faint).addTo(group);
      }
    }

    L.circleMarker(home, dot("#1F6B45", 9)).bindTooltip("You").addTo(group);

    if (points.length > 1) {
      m.fitBounds(L.latLngBounds(points), { padding: [36, 36], maxZoom: 16 });
    } else if (t.riders_nearby.length) {
      m.fitBounds(
        L.latLngBounds([home, ...t.riders_nearby.map((r) => [r.lat, r.lng] as L.LatLngTuple)]),
        { padding: [36, 36], maxZoom: 15 },
      );
    } else {
      m.setView(home, 15);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const label = t.rider
    ? `Map showing you and your rider, about ${t.rider.eta_minutes} minutes away`
    : `Map showing you and ${t.riders_nearby.length} riders nearby`;
  return <div ref={box} className="map" style={{ height }} role="img" aria-label={label} />;
}
