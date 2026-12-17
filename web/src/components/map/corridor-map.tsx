"use client";

import { Fragment, useEffect, useMemo, useRef } from "react";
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
  html: `<div class="moving-train" aria-hidden="true"><svg viewBox="0 0 28 92" role="presentation"><defs><linearGradient id="train-body" x1="0" x2="1"><stop stop-color="#d8e7e5"/><stop offset=".18" stop-color="#527f88"/><stop offset=".82" stop-color="#31545f"/><stop offset="1" stop-color="#d8e7e5"/></linearGradient></defs><path class="train-shadow" d="M5 9Q5 2 14 2t9 7v73q0 7-9 8T5 82Z"/><path class="train-shell" d="M7 9Q7 4 14 4t7 5v72q0 7-7 7t-7-7Z"/><path class="train-nose" d="M8 12q6-6 12 0v7H8z"/><path class="train-stripe" d="M8 21h12v2H8zM8 77h12v2H8z"/><path class="train-coupler" d="M11 1h6M11 90h6"/><g class="train-windows"><rect x="10" y="26" width="8" height="6" rx="2"/><rect x="10" y="37" width="8" height="6" rx="2"/><rect x="10" y="48" width="8" height="6" rx="2"/><rect x="10" y="59" width="8" height="6" rx="2"/><rect x="10" y="70" width="8" height="5" rx="2"/></g><g class="train-bogies"><path d="M5 23h3v9H5zM20 23h3v9h-3zM5 57h3v9H5zM20 57h3v9h-3z"/><circle cx="6.5" cy="28" r="2"/><circle cx="21.5" cy="28" r="2"/><circle cx="6.5" cy="62" r="2"/><circle cx="21.5" cy="62" r="2"/></g><path class="train-light" d="M11 7q3-2 6 0v2h-6z"/></svg></div>`,
  iconSize: [30, 94],
  iconAnchor: [15, 47],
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
  return (
    <div className="absolute right-3 top-3 z-[500] flex flex-col overflow-hidden rounded-2xl border border-white/10 bg-[#11151dcc] shadow-xl backdrop-blur-md" aria-label="Map controls">
      <IconButton onClick={() => map.zoomIn()} className="!size-10 !text-white" aria-label="Zoom in" title="Zoom in"><Plus className="size-4" /></IconButton>
      <span className="mx-2 border-t border-white/10" />
      <IconButton onClick={() => map.zoomOut()} className="!size-10 !text-white" aria-label="Zoom out" title="Zoom out"><Minus className="size-4" /></IconButton>
      <span className="mx-2 border-t border-white/10" />
      <IconButton onClick={() => points.length > 1 && map.fitBounds(L.latLngBounds(points), { padding: [64, 64], maxZoom: 7, animate: true })} className="!size-10 !text-white" aria-label="Fit route" title="Fit route"><LocateFixed className="size-4" /></IconButton>
    </div>
  );
}

function MovingTrain({ route }: { route: Station[] }) {
  const reduced = useReducedMotion();
  const markerRef = useRef<L.Marker | null>(null);
  useEffect(() => {
    if (route.length < 2) return;
    const lengths: number[] = [0];
    for (let i = 1; i < route.length; i++) lengths.push(lengths[i - 1] + L.latLng(route[i - 1].lat, route[i - 1].lon).distanceTo([route[i].lat, route[i].lon]));
    const total = lengths[lengths.length - 1];
    if (!total) return;
    let frame = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const progress = reduced ? 0 : ((now - start) % 26000) / 26000;
      const distance = progress * total;
      let i = 1;
      while (i < lengths.length - 1 && lengths[i] < distance) i++;
      const a = route[i - 1], b = route[i];
      const part = (distance - lengths[i - 1]) / Math.max(1, lengths[i] - lengths[i - 1]);
      const lat = a.lat + (b.lat - a.lat) * part;
      const lon = a.lon + (b.lon - a.lon) * part;
      // SVG points north by default. Turn it to follow the route's local bearing.
      const angle = (Math.atan2(-(b.lat - a.lat), b.lon - a.lon) * 180) / Math.PI + 90;
      markerRef.current?.setLatLng([lat, lon]);
      const train = markerRef.current?.getElement()?.querySelector<HTMLElement>(".moving-train");
      if (train) train.style.transform = `rotate(${angle}deg)`;
      if (reduced) return;
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [route, reduced]);
  return <Marker ref={markerRef} position={[route[0].lat, route[0].lon]} icon={trainIcon} zIndexOffset={100} interactive={false} />;
}

export function CorridorMap({
  stations, legs = [], transfer, fogAt, selected, onSelect, className,
}: {
  stations: Station[]; legs?: MapLeg[]; transfer?: string; fogAt?: { code: string; band: "low" | "medium" | "high" }[]; selected?: string | null; onSelect?: (code: string) => void; className?: string;
}) {
  const byCode = useMemo(() => new Map(stations.map((s) => [s.code, s])), [stations]);
  const mappedLegs = useMemo(() => legs.map((leg) => ({ leg, points: leg.codes.map((code) => byCode.get(code)).filter((s): s is Station => Boolean(s && Number.isFinite(s.lat) && Number.isFinite(s.lon))) })), [legs, byCode]);
  const allPoints = useMemo(() => mappedLegs.flatMap((l) => l.points), [mappedLegs]);
  const firstTrainRoute = mappedLegs.find((l) => l.leg.tone === "leg1")?.points ?? [];
  const routeBounds = useMemo<LatLngExpression[]>(() => allPoints.map((s) => [s.lat, s.lon]), [allPoints]);
  const labelled = new Set(legs.flatMap((l) => [l.codes[0], l.codes[l.codes.length - 1]]).concat(transfer ?? []));
  const center: LatLngExpression = allPoints.length ? [allPoints.reduce((n, s) => n + s.lat, 0) / allPoints.length, allPoints.reduce((n, s) => n + s.lon, 0) / allPoints.length] : [26.8, 82.2];

  return (
    <div className={cn("relative h-full min-h-[320px] w-full overflow-hidden rounded-2xl border border-white/10 bg-[#13151d]", className)}>
      <MapContainer center={center} zoom={6} minZoom={5} maxZoom={13} maxBounds={INDIA_REGION_BOUNDS} maxBoundsViscosity={1} zoomControl={false} scrollWheelZoom className="h-full w-full" preferCanvas>
        <TileLayer
          attribution={'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'}
          url="https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png"
          subdomains="abcd"
          maxZoom={19}
        />
        <TileLayer
          attribution={'Railway data &copy; <a href="https://www.openrailwaymap.org/">OpenRailwayMap</a>, map data &copy; OpenStreetMap contributors (CC BY-SA)'}
          url="https://{s}.tiles.openrailwaymap.org/standard/{z}/{x}/{y}.png"
          subdomains="abc"
          opacity={0.72}
          zIndex={250}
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
