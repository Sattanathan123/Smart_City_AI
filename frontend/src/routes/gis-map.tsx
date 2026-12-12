import { createFileRoute } from "@tanstack/react-router";
import { useState, useEffect, useRef } from "react";
import { DashboardShell } from "@/components/DashboardShell";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Filter, Navigation } from "lucide-react";
import { gisApi, GisComplaintPoint, GisProjectPoint, GisHotspotCluster, GisHotspotResponse } from "@/lib/api";

export const Route = createFileRoute("/gis-map")({
  head: () => ({
    meta: [
      { title: "GIS Spatial Map — URBAN PULSE Platform" },
      { name: "description", content: "Interactive Municipal GIS Spatial Map visualization for city projects." },
    ],
  }),
  component: GisMapPage,
});

declare global {
  interface Window {
    L: any;
  }
}

export default function GisMapPage() {
  const [hotspotData, setHotspotData] = useState<GisHotspotResponse | null>(null);
  const [selectedDepartment, setSelectedDepartment] = useState<string>("ALL");
  const [selectedCategory, setSelectedCategory] = useState<string>("ALL");
  const [dateFrom, setDateFrom] = useState<string>("");
  const [dateTo, setDateTo] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeSelection, setActiveSelection] = useState<
    | { type: "complaint"; value: GisComplaintPoint }
    | { type: "project"; value: GisProjectPoint }
    | { type: "hotspot"; value: GisHotspotCluster }
    | null
  >(null);

  const mapRef = useRef<HTMLDivElement>(null);
  const leafletInstanceRef = useRef<any>(null);
  const markersLayerRef = useRef<any>(null);

  useEffect(() => {
    if (!document.getElementById("leaflet-css")) {
      const link = document.createElement("link");
      link.id = "leaflet-css";
      link.rel = "stylesheet";
      link.href = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css";
      document.head.appendChild(link);
    }

    if (!window.L && !document.getElementById("leaflet-js")) {
      const script = document.createElement("script");
      script.id = "leaflet-js";
      script.src = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js";
      script.onload = () => initMap();
      document.body.appendChild(script);
    } else if (window.L) {
      initMap();
    }
  }, []);

  const initMap = () => {
    if (!mapRef.current || leafletInstanceRef.current) return;
    const L = window.L;
    if (!L) return;

    const map = L.map(mapRef.current).setView([0, 0], 2);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map);

    markersLayerRef.current = L.layerGroup().addTo(map);
    leafletInstanceRef.current = map;
  };

  useEffect(() => {
    setLoading(true);
    setError(null);
    gisApi.getHotspots({
      department: selectedDepartment,
      category: selectedCategory,
      dateFrom,
      dateTo,
    })
      .then((data) => setHotspotData(data))
      .catch((err) => setError(err instanceof Error ? err.message : "Unable to load GIS hotspot data"))
      .finally(() => setLoading(false));
  }, [selectedDepartment, selectedCategory, dateFrom, dateTo]);

  useEffect(() => {
    const L = window.L;
    if (!L || !markersLayerRef.current || !leafletInstanceRef.current) return;

    markersLayerRef.current.clearLayers();

    hotspotData?.complaintPoints.forEach((complaint) => {
      if (complaint.latitude == null || complaint.longitude == null) return;
      const marker = L.circleMarker([complaint.latitude, complaint.longitude], {
        radius: 7,
        fillColor: complaint.status === "RESOLVED" ? "#16A34A" : "#DC2626",
        color: "#FFFFFF",
        weight: 2,
        fillOpacity: 0.9,
      });
      marker.bindPopup(`<b>Complaint #${complaint.id}</b><br/>${complaint.category}<br/>${complaint.zone}<br/>${complaint.status}`);
      marker.on("click", () => setActiveSelection({ type: "complaint", value: complaint }));
      markersLayerRef.current.addLayer(marker);
    });

    hotspotData?.projectPoints.forEach((project) => {
      if (project.latitude == null || project.longitude == null) return;
      const marker = L.circleMarker([project.latitude, project.longitude], {
        radius: 9,
        fillColor: "#2563EB",
        color: "#FFFFFF",
        weight: 2,
        fillOpacity: 0.85,
      });
      marker.bindPopup(`<b>${project.projectName}</b><br/>${project.department}<br/>${project.zone}<br/>${project.status}`);
      marker.on("click", () => setActiveSelection({ type: "project", value: project }));
      markersLayerRef.current.addLayer(marker);
    });

    hotspotData?.clusters.forEach((cluster) => {
      const color = cluster.severity === "HIGH" ? "#DC2626" : cluster.severity === "MEDIUM" ? "#F59E0B" : "#16A34A";
      const circle = L.circle([cluster.centerLatitude, cluster.centerLongitude], {
        radius: cluster.radiusMeters,
        color,
        weight: 2,
        fillColor: color,
        fillOpacity: 0.22,
      });
      circle.bindPopup(`<b>${cluster.clusterId}</b><br/>${cluster.complaintCount} complaints<br/>Severity: ${cluster.severity}`);
      circle.on("click", () => setActiveSelection({ type: "hotspot", value: cluster }));
      markersLayerRef.current.addLayer(circle);
    });
  }, [hotspotData]);

  const departments = ["ALL", "Road", "Water", "Electricity", "Drainage", "Waste Management"];
  const categories = ["ALL", "Road Damage", "Water Leakage", "Street Light Failure", "Garbage Issue", "Drainage Problem"];

  const handleRecenter = () => {
    if (!leafletInstanceRef.current || !window.L) return;
    const points: [number, number][] = [];
    hotspotData?.complaintPoints.forEach((point) => {
      if (point.latitude != null && point.longitude != null) points.push([point.latitude, point.longitude]);
    });
    hotspotData?.projectPoints.forEach((point) => {
      if (point.latitude != null && point.longitude != null) points.push([point.latitude, point.longitude]);
    });
    hotspotData?.clusters.forEach((cluster) => points.push([cluster.centerLatitude, cluster.centerLongitude]));
    if (points.length === 0) {
      leafletInstanceRef.current.setView([0, 0], 2);
    } else if (points.length === 1) {
      leafletInstanceRef.current.setView(points[0], 12);
    } else {
      leafletInstanceRef.current.fitBounds(window.L.latLngBounds(points), { padding: [30, 30] });
    }
  };

  return (
    <DashboardShell title="GIS Project Interactive Map" subtitle="Municipal Spatial Infrastructure Coordinates">
      <div className="space-y-4">
        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-[#E2E8F0] pb-3">
          <div>
            <Badge variant="outline" className="bg-[#1E3A8A]/10 text-[#1E3A8A] border-[#1E3A8A]/30 font-bold text-[10px]">
              Geospatial Infrastructure Intelligence
            </Badge>
            <h1 className="text-2xl font-black tracking-tight text-[#0F172A] mt-1">Geospatial Infrastructure Map</h1>
          </div>
          <Button variant="outline" size="sm" onClick={handleRecenter} className="gap-2 text-xs border-[#E2E8F0] text-[#0F172A] hover:bg-[#F1F5F9]">
            <Navigation className="h-4 w-4" /> Recenter Map
          </Button>
        </div>

        {/* Filters */}
        <Card className="border border-[#E2E8F0] bg-[#FFFFFF] shadow-sm">
          <CardContent className="p-3 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex flex-wrap items-center gap-3">
              <div className="flex items-center gap-1.5 font-bold text-[#0F172A]">
                <Filter className="h-4 w-4 text-[#1E3A8A]" /> GIS Filters:
              </div>

              <div className="flex items-center gap-1.5">
                <span className="text-slate-600 font-medium">Department:</span>
                <select
                  value={selectedDepartment}
                  onChange={(e) => setSelectedDepartment(e.target.value)}
                  className="h-8 text-xs rounded border border-[#E2E8F0] bg-white px-2 text-[#0F172A] font-semibold"
                >
                  {departments.map((d) => (
                    <option key={d} value={d} className="bg-white text-[#0F172A]">{d}</option>
                  ))}
                </select>
              </div>

              <div className="flex items-center gap-1.5">
                <span className="text-slate-600 font-medium">Category:</span>
                <select
                  value={selectedCategory}
                  onChange={(e) => setSelectedCategory(e.target.value)}
                  className="h-8 text-xs rounded border border-[#E2E8F0] bg-white px-2 text-[#0F172A] font-semibold"
                >
                  {categories.map((category) => (
                    <option key={category} value={category}>{category}</option>
                  ))}
                </select>
              </div>

              <label className="flex items-center gap-1.5 text-slate-600">
                From
                <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} className="h-8 text-xs rounded border border-[#E2E8F0] px-2" />
              </label>
              <label className="flex items-center gap-1.5 text-slate-600">
                To
                <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} className="h-8 text-xs rounded border border-[#E2E8F0] px-2" />
              </label>
            </div>

            {/* Map Legend */}
            <div className="flex items-center gap-3 font-bold text-[11px] text-[#0F172A]">
              <span className="flex items-center gap-1"><span className="h-3 w-3 rounded-full bg-[#DC2626]"></span> Complaint</span>
              <span className="flex items-center gap-1"><span className="h-3 w-3 rounded-full bg-[#2563EB]"></span> Project</span>
              <span className="flex items-center gap-1"><span className="h-3 w-3 rounded-full border-2 border-[#F59E0B]"></span> Hotspot</span>
            </div>
          </CardContent>
        </Card>

        {/* Map Canvas & Inspector */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 relative min-h-[500px] rounded-lg border border-[#E2E8F0] shadow-sm overflow-hidden z-0 bg-slate-900">
            <div ref={mapRef} className="absolute inset-0 h-full w-full z-0"></div>
          </div>

          <div className="space-y-4">
            {loading ? (
              <Card className="p-6 text-center text-slate-500 text-xs font-medium border-[#E2E8F0] bg-[#FFFFFF]">
                Loading GIS data...
              </Card>
            ) : error ? (
              <Card className="p-6 text-center text-red-600 text-xs font-medium border-red-200 bg-red-50">
                {error}
              </Card>
            ) : activeSelection ? (
              <Card className="border border-[#E2E8F0] bg-[#FFFFFF] shadow-sm">
                <CardHeader className="pb-3 border-b border-[#E2E8F0] bg-[#F8FAFC]">
                  <div className="flex items-center justify-between">
                    <Badge variant="outline" className="bg-[#1E3A8A]/10 text-[#1E3A8A] border-[#1E3A8A]/20 font-bold">
                      {activeSelection.type === "hotspot" ? "HOTSPOT" : activeSelection.value.zone}
                    </Badge>
                  </div>
                  <CardTitle className="text-base font-bold text-[#0F172A] mt-2">
                    {activeSelection.type === "complaint"
                      ? `Complaint #${activeSelection.value.id}`
                      : activeSelection.type === "project"
                        ? activeSelection.value.projectName
                        : activeSelection.value.clusterId}
                  </CardTitle>
                </CardHeader>
                <CardContent className="p-4 space-y-3 text-xs bg-[#FFFFFF]">
                  {activeSelection.type === "complaint" && (
                    <>
                      <p><b>Category:</b> {activeSelection.value.category}</p>
                      <p><b>Status:</b> {activeSelection.value.status}</p>
                      <p><b>Zone:</b> {activeSelection.value.zone}</p>
                    </>
                  )}
                  {activeSelection.type === "project" && (
                    <>
                      <p><b>Department:</b> {activeSelection.value.department}</p>
                      <p><b>Status:</b> {activeSelection.value.status}</p>
                      <p><b>Zone:</b> {activeSelection.value.zone}</p>
                    </>
                  )}
                  {activeSelection.type === "hotspot" && (
                    <>
                      <p><b>Complaint count:</b> {activeSelection.value.complaintCount}</p>
                      <p><b>Unresolved:</b> {activeSelection.value.unresolvedCount}</p>
                      <p><b>Density:</b> {activeSelection.value.densityPerKm2} complaints/km²</p>
                      <p><b>Severity:</b> {activeSelection.value.severity} ({activeSelection.value.severityScore}%)</p>
                      <p><b>Complaint IDs:</b> {activeSelection.value.associatedComplaintIds.join(", ")}</p>
                    </>
                  )}
                </CardContent>
              </Card>
            ) : (
              <Card className="p-6 text-center text-slate-500 text-xs font-medium border-[#E2E8F0] bg-[#FFFFFF]">
                Select a real complaint, project, or hotspot on the map for details.
              </Card>
            )}
          </div>
        </div>
      </div>
    </DashboardShell>
  );
}
