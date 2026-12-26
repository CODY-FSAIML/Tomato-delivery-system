import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef, useState } from "react";
import type { Order } from "./api";
export default function Map({ o }: { o: Order }) {
  const [streets, toggle] = useState(false);
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const map = L.map(el.current!, { scrollWheelZoom: false });
    if (streets)
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution:
          '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
      }).addTo(map);
    const points = [o.pickup, o.delivery];
    map.fitBounds(L.latLngBounds(points), { padding: [40, 40], maxZoom: 15 });
    L.polyline(points, { color: "#676354", dashArray: "6 8" }).addTo(map);
    function dot(p: L.LatLngExpression, label: string, color: string) {
      L.circleMarker(p, {
        color: "white",
        fillColor: color,
        fillOpacity: 1,
        radius: 10,
      })
        .addTo(map)
        .bindTooltip(label, {
          permanent: true,
          direction: color === "#216143" ? "bottom" : "top",
        });
    }
    dot(o.pickup, "Kitchen", "#282722");
    dot(o.delivery, "Drop-off", "#c8351f");
    if (o.rider_location)
      dot(o.rider_location, o.rider_online ? "Rider" : "Last seen", "#216143");
    return () => {
      map.remove();
    };
  }, [
    streets,
    o.pickup.lat,
    o.pickup.lng,
    o.delivery.lat,
    o.delivery.lng,
    o.rider_location?.lat,
    o.rider_location?.lng,
    o.rider_online,
  ]);
  return (
    <>
      <div className="map" ref={el} aria-label="Delivery coordinates" />
      <button aria-pressed={streets} onClick={() => toggle(!streets)}>
        {streets ? "Hide streets" : "Load OpenStreetMap streets"}
      </button>
      <p>Coordinate view · straight line, no traffic data</p>
    </>
  );
}
