import { createFileRoute } from "@tanstack/react-router";
import { useState, useEffect, useRef } from "react";
import { DashboardShell } from "@/components/DashboardShell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Flame, Filter, ZoomIn, ZoomOut } from "lucide-react";
import { gisApi, GisHotspotCluster, GisHotspotResponse } from "@/lib/api";

export const Route = createFileRoute("/conflict-heatmap")({
  head: () => ({
    meta: [
      { title: "Spatial Conflict Heat Map — URBAN PULSE Platform" },
      { name: "description", content: "Interactive Municipal GIS Spatial overlap risk density heatmap." },
    ],
  }),
  component: ConflictHeatmapPage,
});

declare global {
  interface Window {
    L: any;
  }
}

export default function ConflictHeatmapPage() {
  const [departmentFilter, setDepartmentFilter] = useState("ALL");
  const [hotspotData, setHotspotData] = useState<GisHotspotResponse | null>(null);
  const [selectedZone, setSelectedZone] = useState<GisHotspotCluster | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const mapRef = useRef<HTMLDivElement>(null);
  const leafletInstanceRef = useRef<any>(null);
  const heatCirclesLayerRef = useRef<any>(null);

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
      script.onload = () => initHeatmap();
      document.body.appendChild(script);
    } else if (window.L) {
      initHeatmap();
    }
  }, []);

  const initHeatmap = () => {
    if (!mapRef.current || leafletInstanceRef.current) return;
    const L = window.L;
    if (!L) return;

    const map = L.map(mapRef.current).setView([0, 0], 2);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map);

    heatCirclesLayerRef.current = L.layerGroup().addTo(map);
    leafletInstanceRef.current = map;
    renderHeatCircles();
  };

  const renderHeatCircles = () => {
    const L = window.L;
    if (!L || !heatCirclesLayerRef.current) return;

    heatCirclesLayerRef.current.clearLayers();

    hotspotData?.clusters.forEach((cluster) => {
      const color = cluster.severity === "HIGH"
        ? "#DC2626"
        : cluster.severity === "MEDIUM"
          ? "#F59E0B"
          : "#16A34A";

      const glowCircle = L.circle([cluster.centerLatitude, cluster.centerLongitude], {
        radius: cluster.radiusMeters * 1.5,
        fillColor: color,
        fillOpacity: 0.25,
        color: "transparent",
      });

      const coreCircle = L.circle([cluster.centerLatitude, cluster.centerLongitude], {
        radius: cluster.radiusMeters,
        fillColor: color,
        fillOpacity: 0.6,
        color,
        weight: 2,
      });

      coreCircle.bindPopup(`
        <div style="font-family: sans-serif; padding: 4px; color: #0F172A;">
          <b style="font-size: 13px; color: ${color};">${cluster.clusterId} — ${cluster.severity} RISK</b><br/>
          <div style="margin-top: 4px; font-size: 11px; color: #0F172A;">
            <b>Severity Score:</b> ${cluster.severityScore}%<br/>
            <b>Complaints:</b> ${cluster.complaintCount}<br/>
            <b>Density:</b> ${cluster.densityPerKm2}/km²
          </div>
        </div>
      `);

      coreCircle.on("click", () => setSelectedZone(cluster));
      heatCirclesLayerRef.current.addLayer(glowCircle);
      heatCirclesLayerRef.current.addLayer(coreCircle);
    });
  };

  useEffect(() => {
    setLoading(true);
    setError(null);
    gisApi.getHotspots({ department: departmentFilter })
      .then((data) => {
        setHotspotData(data);
        setSelectedZone(data.clusters[0] ?? null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Unable to load hotspot data"))
      .finally(() => setLoading(false));
  }, [departmentFilter]);

  useEffect(() => {
    renderHeatCircles();
  }, [hotspotData, departmentFilter]);

  const handleZoom = (delta: number) => {
    if (leafletInstanceRef.current) {
      const currentZoom = leafletInstanceRef.current.getZoom();
      leafletInstanceRef.current.setZoom(currentZoom + delta);
    }
  };

  return (
    <DashboardShell title="Spatial Conflict Heat Map" subtitle="Municipal Spatial Overlap Density Hotspot Map">
      <div className="space-y-4">
        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-[#E2E8F0] pb-3">
          <div>
            <Badge variant="outline" className="bg-[#DC2626]/10 text-[#DC2626] border-[#DC2626]/30 font-bold text-[10px]">
              Spatial Density Risk Heatmap
            </Badge>
            <h1 className="text-2xl font-black tracking-tight text-[#0F172A] mt-1 flex items-center gap-2">
              Urban Conflict Heat Map <Flame className="h-5 w-5 text-[#DC2626]" />
            </h1>
          </div>

          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" onClick={() => handleZoom(1)} className="gap-1 text-xs border-[#E2E8F0] text-[#0F172A] hover:bg-[#F1F5F9]">
              <ZoomIn className="h-4 w-4" /> Zoom In
            </Button>
            <Button variant="outline" size="sm" onClick={() => handleZoom(-1)} className="gap-1 text-xs border-[#E2E8F0] text-[#0F172A] hover:bg-[#F1F5F9]">
              <ZoomOut className="h-4 w-4" /> Zoom Out
            </Button>
          </div>
        </div>

        {/* Heatmap Controls Bar */}
        <Card className="border border-[#E2E8F0] bg-[#FFFFFF] shadow-sm">
          <CardContent className="p-3 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex items-center gap-2">
              <Filter className="h-4 w-4 text-[#1E3A8A]" />
              <span className="font-bold text-[#0F172A]">Department Filter:</span>
              <select
                value={departmentFilter}
                onChange={(e) => setDepartmentFilter(e.target.value)}
                className="h-8 text-xs rounded border border-[#E2E8F0] bg-white px-2 text-[#0F172A] font-semibold"
              >
                <option value="ALL" className="bg-white text-[#0F172A]">All Departments</option>
                <option value="Road" className="bg-white text-[#0F172A]">Road Department</option>
                <option value="Water" className="bg-white text-[#0F172A]">Water Department</option>
                <option value="Electricity" className="bg-white text-[#0F172A]">Electricity Department</option>
                <option value="Drainage" className="bg-white text-[#0F172A]">Drainage Department</option>
              </select>
            </div>

            <div className="flex items-center gap-3 font-bold text-[11px] text-[#0F172A]">
              <span className="flex items-center gap-1"><span className="h-3 w-3 rounded-full bg-[#DC2626] animate-pulse"></span> Critical (&gt;80%)</span>
              <span className="flex items-center gap-1"><span className="h-3 w-3 rounded-full bg-[#F59E0B]"></span> High (70-80%)</span>
              <span className="flex items-center gap-1"><span className="h-3 w-3 rounded-full bg-[#3B82F6]"></span> Moderate (50-70%)</span>
              <span className="flex items-center gap-1"><span className="h-3 w-3 rounded-full bg-[#16A34A]"></span> Low (&lt;50%)</span>
            </div>
          </CardContent>
        </Card>

        {/* Map & Inspector */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 relative min-h-[500px] rounded-lg border border-[#E2E8F0] shadow-sm overflow-hidden z-0 bg-slate-900">
            <div ref={mapRef} className="absolute inset-0 h-full w-full z-0"></div>
          </div>

          <div className="space-y-4">
            {loading ? (
              <Card className="p-6 text-center text-slate-500 text-xs font-medium border-[#E2E8F0] bg-[#FFFFFF]">
                Loading hotspot data...
              </Card>
            ) : error ? (
              <Card className="p-6 text-center text-red-600 text-xs font-medium border-red-200 bg-red-50">
                {error}
              </Card>
            ) : selectedZone ? (
              <Card className="border border-[#E2E8F0] bg-[#FFFFFF] shadow-sm">
                <CardHeader className="pb-3 border-b border-[#E2E8F0] bg-[#F8FAFC]">
                  <div className="flex items-center justify-between">
                    <Badge variant="outline" className="bg-[#DC2626]/10 text-[#DC2626] border-[#DC2626]/20 font-bold">
                      {selectedZone.clusterId}
                    </Badge>
                    <Badge className={selectedZone.severity === "HIGH" ? "bg-[#DC2626] text-white font-bold" : selectedZone.severity === "MEDIUM" ? "bg-[#F59E0B] text-white font-bold" : "bg-[#16A34A] text-white font-bold"}>
                      {selectedZone.severity} RISK
                    </Badge>
                  </div>
                  <CardTitle className="text-base font-bold text-[#0F172A] mt-2 flex items-center gap-2">
                    <Flame className="h-4 w-4 text-[#DC2626]" /> Complaint Hotspot
                  </CardTitle>
                </CardHeader>
                <CardContent className="p-4 space-y-3 text-xs bg-[#FFFFFF]">
                  <div className="p-3 rounded border border-[#E2E8F0] bg-[#F8FAFC] space-y-1">
                    <span className="font-bold text-[#0F172A] block">Mitigation Strategy</span>
                    <p className="text-slate-600 leading-relaxed text-[11px] font-medium">
                      Coordinate department field teams and resolve {selectedZone.unresolvedCount} unresolved complaints associated with this cluster.
                    </p>
                    <p className="text-slate-600 leading-relaxed text-[11px] font-medium">
                      {selectedZone.complaintCount} complaints · {selectedZone.densityPerKm2} complaints/km² · severity {selectedZone.severityScore}%.
                    </p>
                  </div>
                </CardContent>
              </Card>
            ) : (
              <Card className="p-6 text-center text-slate-500 text-xs font-medium border-[#E2E8F0] bg-[#FFFFFF]">
                Click any heatmap zone circle to inspect risk parameters.
              </Card>
            )}
          </div>
        </div>
      </div>
    </DashboardShell>
  );
}
