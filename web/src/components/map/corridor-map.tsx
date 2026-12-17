"use client";

import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { CircleMarker, MapContainer, Marker, Polyline, TileLayer, Tooltip, useMap } from "react-leaflet";
import L, { type LatLngExpression } from "leaflet";
import { LocateFixed, Minus, Plus } from "lucide-react";
import IconButton from "@mui/material/IconButton";
import type { Station } from "@/lib/corridor";
import { useReducedMotion } from "@/hooks/use-reduced-motion";
import { cn } from "@/lib/utils";

export type MapLeg = { codes: string[]; tone: "leg1" | "leg2" | "alt" };

const routeColors = { leg1: "#d9dfdd", leg2: "#a8c78d", alt: "#8a82be" };
const trainIcon = L.divIcon({
  className: "train-marker-shell",
  html: `<div class="moving-train" aria-hidden="true"><img src="/images/train-marker.svg" alt="" draggable="false" /></div>`,
  iconSize: [22, 66],
  iconAnchor: [11, 33],
});

const INDIA_REGION_BOUNDS: L.LatLngBoundsExpression = [[5, 65], [38.5, 100]];

function FitRoute({ points }: { points: LatLngExpression[] }) {
  const map = useMap();
  useEffect(() => {
    if (points.length > 1) map.fitBounds(L.latLngBounds(points), { padding: [64, 64], maxZoom: 7, animate: false });
  }, [map, points]);
  return null;
}

function Controls({ points }: { points: LatLngExpression[] }) {
  const map = useMap();
  const [zoom, setZoom] = useState(map.getZoom());
  useEffect(() => {
    const updateZoom = () => setZoom(map.getZoom());
    map.on("zoomend", updateZoom);
    return () => { map.off("zoomend", updateZoom); };
  }, [map]);
  return (
    <div className="absolute right-3 top-3 z-[500] flex flex-col overflow-hidden rounded-2xl border border-white/10 bg-[#11151dcc] shadow-xl backdrop-blur-md" aria-label="Map controls">
      <IconButton onClick={() => map.zoomIn()} className="!size-10 !text-white" aria-label="Zoom in" title="Zoom in"><Plus className="size-4" /></IconButton>
      <span className="mx-2 border-t border-white/10" />
      <IconButton onClick={() => map.zoomOut()} disabled={zoom <= 6} className="!size-10 !text-white" aria-label="Zoom out" title={zoom <= 6 ? "Minimum regional zoom" : "Zoom out"}><Minus className="size-4" /></IconButton>
      <span className="mx-2 border-t border-white/10" />
      <IconButton onClick={() => points.length > 1 && map.fitBounds(L.latLngBounds(points), { padding: [64, 64], maxZoom: 7, animate: true })} className="!size-10 !text-white" aria-label="Fit route" title="Fit route"><LocateFixed className="size-4" /></IconButton>
    </div>
  );
}

function MovingTrain({ route }: { route: Station[] }) {
  const reduced = useReducedMotion();
  const map = useMap();
  const markerRef = useRef<L.Marker | null>(null);
  const [position, setPosition] = useState<[number, number]>([route[0]?.lat ?? 27, route[0]?.lon ?? 81]);
  useEffect(() => {
    if (route.length < 2) return;
    const lengths: number[] = [0];
    for (let i = 1; i < route.length; i++) lengths.push(lengths[i - 1] + L.latLng(route[i - 1].lat, route[i - 1].lon).distanceTo([route[i].lat, route[i].lon]));
    const total = lengths[lengths.length - 1];
    if (!total) return;
    let frame = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const progress = reduced ? 0.42 : ((now - start) % 26000) / 26000;
      const distance = progress * total;
      let i = 1;
      while (i < lengths.length - 1 && lengths[i] < distance) i++;
      const a = route[i - 1], b = route[i];
      const part = (distance - lengths[i - 1]) / Math.max(1, lengths[i] - lengths[i - 1]);
      const lat = a.lat + (b.lat - a.lat) * part;
      const lon = a.lon + (b.lon - a.lon) * part;
      // SVG points north by default. Turn it to follow the route's local bearing.
      const angle = (Math.atan2(-(b.lat - a.lat), b.lon - a.lon) * 180) / Math.PI + 90;
      const train = markerRef.current?.getElement()?.querySelector<HTMLElement>(".moving-train");
      if (train) {
        const scale = Math.max(0.68, Math.min(1.2, 0.68 + (map.getZoom() - 6) * 0.17));
        train.style.transform = `rotate(${angle}deg) scale(${scale})`;
        // A short fade at each end hides the loop reset instead of snapping across the map.
        const fade = reduced ? 1 : Math.min(1, progress / 0.055, (1 - progress) / 0.055);
        train.style.opacity = String(Math.max(0, fade));
      }
      setPosition([lat, lon]);
      if (reduced) return;
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [route, reduced]);
  return <Marker ref={markerRef} position={position} icon={trainIcon} zIndexOffset={100} interactive={false} />;
}

export function CorridorMap({
  stations, legs = [], transfer, fogAt, selected, onSelect, className,
}: {
  stations: Station[]; legs?: MapLeg[]; transfer?: string; fogAt?: { code: string; band: "low" | "medium" | "high" }[]; selected?: string | null; onSelect?: (code: string) => void; className?: string;
}) {
  const byCode = useMemo(() => new Map(stations.map((s) => [s.code, s])), [stations]);
  const mappedLegs = useMemo(() => legs.map((leg) => ({ leg, points: leg.codes.map((code) => byCode.get(code)).filter((s): s is Station => Boolean(s && Number.isFinite(s.lat) && Number.isFinite(s.lon))) })), [legs, byCode]);
  const allPoints = useMemo(() => mappedLegs.flatMap((l) => l.points), [mappedLegs]);
  const firstTrainRoute = mappedLegs.find((l) => l.leg.tone === "leg1" && l.points.length > 1)?.points
    ?? mappedLegs.find((l) => l.points.length > 1)?.points
    ?? [];
  const routeBounds = useMemo<LatLngExpression[]>(() => allPoints.map((s) => [s.lat, s.lon]), [allPoints]);
  const labelled = new Set(legs.flatMap((l) => [l.codes[0], l.codes[l.codes.length - 1]]).concat(transfer ?? []));
  const center: LatLngExpression = allPoints.length ? [allPoints.reduce((n, s) => n + s.lat, 0) / allPoints.length, allPoints.reduce((n, s) => n + s.lon, 0) / allPoints.length] : [26.8, 82.2];

  return (
    <div className={cn("relative h-full min-h-[320px] w-full overflow-hidden rounded-2xl border border-white/10 bg-[#13151d]", className)}>
      <MapContainer center={center} zoom={6} minZoom={6} maxZoom={13} maxBounds={INDIA_REGION_BOUNDS} maxBoundsViscosity={1} zoomControl={false} scrollWheelZoom className="h-full w-full" preferCanvas>
        <TileLayer
          attribution={'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          maxZoom={19}
        />
        <FitRoute points={routeBounds} />
        {mappedLegs.map(({ leg, points }, index) => {
          const coords = points.map((s) => [s.lat, s.lon] as LatLngExpression);
          return (
            <Fragment key={`${leg.tone}-${index}`}>
              <Polyline positions={coords} pathOptions={{ color: "#090d10", weight: leg.tone === "alt" ? 5 : 8, opacity: .76, dashArray: leg.tone === "alt" ? "8 9" : undefined, lineCap: "round", lineJoin: "round" }} />
              <Polyline positions={coords} pathOptions={{ color: routeColors[leg.tone], weight: leg.tone === "alt" ? 2 : 2.5, opacity: leg.tone === "alt" ? .72 : .95, dashArray: leg.tone === "alt" ? "8 9" : undefined, lineCap: "round", lineJoin: "round" }} />
              {leg.tone !== "alt" && <Polyline positions={coords} pathOptions={{ color: "#f1f2ed", weight: 3, opacity: .62, dashArray: "1 10", lineCap: "round" }} />}
            </Fragment>
          );
        })}
        {fogAt?.map((f) => {
          const station = byCode.get(f.code);
          return station ? <CircleMarker key={f.code} center={[station.lat, station.lon]} radius={f.band === "high" ? 18 : f.band === "medium" ? 13 : 9} pathOptions={{ color: "#a4b4c5", weight: 1, fillColor: "#a4b4c5", fillOpacity: .12 }} /> : null;
        })}
        {stations.filter((s) => Number.isFinite(s.lat) && Number.isFinite(s.lon)).map((s) => {
          const isTransfer = s.code === transfer;
          return (
            <CircleMarker key={s.code} center={[s.lat, s.lon]} radius={isTransfer ? 7 : s.code === selected ? 6 : 4} eventHandlers={onSelect ? { click: () => onSelect(s.code) } : undefined} pathOptions={{ color: isTransfer ? "#b9fa55" : s.code === selected ? "#b9fa55" : "#d3d8d5", weight: isTransfer || s.code === selected ? 2 : 1.5, fillColor: isTransfer ? "#b9fa55" : "#16191f", fillOpacity: 1 }}>
              {(labelled.has(s.code) || s.code === selected) && <Tooltip permanent direction="top" offset={[0, -7]}>{s.name}{isTransfer ? " · change" : ""}</Tooltip>}
            </CircleMarker>
          );
        })}
        {firstTrainRoute.length > 1 && <MovingTrain route={firstTrainRoute} />}
        <Controls points={routeBounds} />
      </MapContainer>
    </div>
  );
}
