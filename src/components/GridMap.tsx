import { useEffect, useMemo, useRef, useState } from 'react';
import * as maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import maplibreWorkerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';
import { resolveRasterUrl } from '../services/api';
import { GRID_SIZE } from '../fixtures/demo';
import { useMission } from '../store/mission';

if (typeof maplibregl.setWorkerUrl === 'function') {
  maplibregl.setWorkerUrl(maplibreWorkerUrl);
}

type PolygonGeom = {
  type: 'Polygon';
  coordinates: number[][][];
};

type LineGeom = {
  type: 'LineString';
  coordinates: number[][];
};

type GeoFeature<G> = {
  type: 'Feature';
  properties: Record<string, unknown>;
  geometry: G;
};

type GeoFeatureCollection<G> = {
  type: 'FeatureCollection';
  features: GeoFeature<G>[];
};

interface HoverInfo {
  row: number;
  col: number;
  risk: number;
  elev: number;
  fuel: string;
  stateLabel: string;
  x: number;
  y: number;
}

const STATE_NAMES = ['UNBURNED', 'BURNING', 'CONTAINED', 'BURNED'] as const;

function riskToRgba(risk: number, alpha = 0.62): string {
  const t = Math.max(0, Math.min(1, risk / 100));
  if (t < 0.35) {
    return `rgba(74, 175, 118, ${(alpha * 0.45).toFixed(2)})`;
  }
  if (t < 0.6) {
    return `rgba(229, 174, 68, ${(alpha * 0.68).toFixed(2)})`;
  }
  if (t < 0.8) {
    return `rgba(242, 120, 76, ${(alpha * 0.82).toFixed(2)})`;
  }
  return `rgba(235, 68, 44, ${(alpha * 0.92).toFixed(2)})`;
}

export default function GridMap({
  onSelectIgnition,
}: {
  onSelectIgnition?: (row: number, col: number) => void;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const [mapReady, setMapReady] = useState(false);
  const [webglError, setWebglError] = useState<string | null>(null);
  const [hover, setHover] = useState<HoverInfo | null>(null);

  const {
    gisGrid,
    layers,
    scenario,
    frame,
    baselineFrames,
    optimizedFrames,
    selectedCell,
    selectCell,
    pickIgnitionMode,
    environment,
  } = useMission();

  const activeFrames = scenario === 'baseline' ? baselineFrames : optimizedFrames;
  const currentFrame = activeFrames[Math.min(frame, activeFrames.length - 1)];

  const gridGeoJson = useMemo(() => {
    const [west, south, east, north] = gisGrid.bounds;
    const dLat = (north - south) / GRID_SIZE;
    const dLon = (east - west) / GRID_SIZE;
    const features: GeoFeature<PolygonGeom>[] = [];
    for (let r = 0; r < GRID_SIZE; r++) {
      const top = north - r * dLat;
      const bottom = top - dLat;
      for (let c = 0; c < GRID_SIZE; c++) {
        const left = west + c * dLon;
        const right = left + dLon;
        const idx = r * GRID_SIZE + c;
        const st = currentFrame?.stateGrid[idx] ?? 0;
        const risk = currentFrame?.riskGrid[idx] ?? 20;
        const inten = currentFrame?.intensityGrid[idx] ?? 0;
        const moist = gisGrid.moisture[idx] ?? 40;
        const veg = gisGrid.vegetation[idx] ?? 0.5;

        let fill = 'rgba(0,0,0,0)';
        if (st === 1) {
          const glow = Math.min(0.95, 0.58 + inten * 0.37);
          fill = `rgba(255, 78, 36, ${glow.toFixed(2)})`;
        } else if (st === 2) {
          fill = 'rgba(68, 214, 198, 0.78)';
        } else if (st === 3) {
          fill = 'rgba(42, 26, 24, 0.82)';
        } else if (layers.risk) {
          fill = riskToRgba(risk);
        } else if (layers.moisture) {
          const m = Math.max(0, Math.min(1, moist / 90));
          fill = `rgba(52, ${Math.round(115 + m * 95)}, ${Math.round(155 + m * 85)}, 0.48)`;
        } else if (layers.vegetation) {
          fill = `rgba(48, ${Math.round(110 + veg * 105)}, 68, 0.46)`;
        }

        features.push({
          type: 'Feature',
          properties: {
            idx,
            row: r,
            col: c,
            risk,
            st,
            fill,
          },
          geometry: {
            type: 'Polygon',
            coordinates: [
              [
                [left, top],
                [right, top],
                [right, bottom],
                [left, bottom],
                [left, top],
              ],
            ],
          },
        });
      }
    }
    return {
      type: 'FeatureCollection' as const,
      features,
    };
  }, [gisGrid, currentFrame, layers.risk, layers.moisture, layers.vegetation]);

  const highlightGeoJson = useMemo(() => {
    const [west, south, east, north] = gisGrid.bounds;
    const dLat = (north - south) / GRID_SIZE;
    const dLon = (east - west) / GRID_SIZE;
    const makePoly = (row: number, col: number, kind: string): GeoFeature<PolygonGeom> => {
      const top = north - row * dLat;
      const bottom = top - dLat;
      const left = west + col * dLon;
      const right = left + dLon;
      return {
        type: 'Feature',
        properties: { kind },
        geometry: {
          type: 'Polygon',
          coordinates: [[[left, top], [right, top], [right, bottom], [left, bottom], [left, top]]],
        },
      };
    };

    const features: GeoFeature<PolygonGeom>[] = [];
    if (selectedCell) {
      features.push(makePoly(selectedCell.row, selectedCell.col, 'selected'));
    }
    features.push(makePoly(environment.ignitionRow, environment.ignitionCol, 'ignition'));
    return { type: 'FeatureCollection' as const, features };
  }, [gisGrid.bounds, selectedCell, environment.ignitionRow, environment.ignitionCol]);

  const unitLinesGeoJson = useMemo(() => {
    const [west, south, east, north] = gisGrid.bounds;
    const dLat = (north - south) / GRID_SIZE;
    const dLon = (east - west) / GRID_SIZE;
    const features: GeoFeature<LineGeom>[] = [];
    if (layers.units && currentFrame) {
      for (const u of currentFrame.resources) {
        if (!u.assignedTarget) continue;
        const [tr, tc] = u.assignedTarget;
        const tLat = north - (tr + 0.5) * dLat;
        const tLon = west + (tc + 0.5) * dLon;
        features.push({
          type: 'Feature',
          properties: { unitId: u.id },
          geometry: {
            type: 'LineString',
            coordinates: [
              [u.lon, u.lat],
              [tLon, tLat],
            ],
          },
        });
      }
    }
    return { type: 'FeatureCollection' as const, features };
  }, [gisGrid.bounds, layers.units, currentFrame]);

  useEffect(() => {
    if (!containerRef.current) return;
    const [west, south, east, north] = gisGrid.bounds;
    const centerLon = (west + east) / 2;
    const centerLat = (south + north) / 2;
    const satUrl = resolveRasterUrl(gisGrid.satelliteUrl);
    const hsUrl = resolveRasterUrl(gisGrid.hillshadeUrl);
    const coords: [[number, number], [number, number], [number, number], [number, number]] = [
      [west, north],
      [east, north],
      [east, south],
      [west, south],
    ];

    let map: maplibregl.Map;
    try {
      map = new maplibregl.Map({
        container: containerRef.current,
        center: [centerLon, centerLat],
        zoom: 12.15,
        minZoom: 10.5,
        maxZoom: 16.5,
        attributionControl: false,
        style: {
          version: 8,
          sources: {
            ...(layers.onlineTiles && (typeof navigator === 'undefined' || navigator.onLine)
              ? {
                  'esri-sat': {
                    type: 'raster' as const,
                    tiles: [
                      'https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
                    ],
                    tileSize: 256,
                  },
                }
              : {}),
            'offline-sat': {
              type: 'image',
              url: satUrl,
              coordinates: coords,
            },
            'dem-hillshade': {
              type: 'image',
              url: hsUrl,
              coordinates: coords,
            },
            'grid-cells': {
              type: 'geojson',
              data: gridGeoJson as GeoFeatureCollection<PolygonGeom> as never,
            },
            'highlight-cells': {
              type: 'geojson',
              data: highlightGeoJson as GeoFeatureCollection<PolygonGeom> as never,
            },
            'unit-paths': {
              type: 'geojson',
              data: unitLinesGeoJson as GeoFeatureCollection<LineGeom> as never,
            },
          },
          layers: [
            {
              id: 'bg',
              type: 'background',
              paint: { 'background-color': '#091012' },
            },
            ...(layers.onlineTiles && (typeof navigator === 'undefined' || navigator.onLine)
              ? [
                  {
                    id: 'esri-sat-layer',
                    type: 'raster' as const,
                    source: 'esri-sat',
                    layout: { visibility: 'visible' as const },
                    paint: { 'raster-opacity': 0.85 },
                  },
                ]
              : []),
            {
              id: 'offline-sat-layer',
              type: 'raster',
              source: 'offline-sat',
              layout: { visibility: layers.satellite ? 'visible' : 'none' },
              paint: { 'raster-opacity': 0.96 },
            },
            {
              id: 'dem-hillshade-layer',
              type: 'raster',
              source: 'dem-hillshade',
              layout: { visibility: layers.elevation ? 'visible' : 'none' },
              paint: { 'raster-opacity': layers.satellite ? 0.34 : 0.88 },
            },
            {
              id: 'grid-fill-layer',
              type: 'fill',
              source: 'grid-cells',
              paint: {
                'fill-color': ['get', 'fill'],
                'fill-opacity': 0.9,
              },
            },
            {
              id: 'grid-line-layer',
              type: 'line',
              source: 'grid-cells',
              layout: { visibility: layers.grid ? 'visible' : 'none' },
              paint: {
                'line-color': 'rgba(182, 203, 194, 0.16)',
                'line-width': 0.6,
              },
            },
            {
              id: 'unit-paths-layer',
              type: 'line',
              source: 'unit-paths',
              paint: {
                'line-color': '#f5b26b',
                'line-width': 1.8,
                'line-dasharray': [2, 2],
              },
            },
            {
              id: 'highlight-layer',
              type: 'line',
              source: 'highlight-cells',
              paint: {
                'line-color': [
                  'match',
                  ['get', 'kind'],
                  'ignition',
                  '#ff4d2e',
                  '#f8faf8',
                ],
                'line-width': 2.2,
              },
            },
          ],
        },
      });
    } catch (err) {
      setWebglError(err instanceof Error ? err.message : 'MapLibre WebGL unavailable');
      return;
    }

    map.addControl(new maplibregl.NavigationControl({ showCompass: true }), 'bottom-left');
    map.addControl(new maplibregl.ScaleControl({ maxWidth: 110, unit: 'metric' }), 'bottom-left');

    map.on('load', () => {
      setMapReady(true);
    });

    map.on('error', () => {
      // Online tiles fail cleanly when offline; offline raster remains active
    });

    const ro =
      typeof ResizeObserver !== 'undefined'
        ? new ResizeObserver(() => {
            map.resize();
          })
        : null;
    if (ro && containerRef.current) {
      ro.observe(containerRef.current);
    }

    mapRef.current = map;
    return () => {
      ro?.disconnect();
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
      setMapReady(false);
    };
    // Initialize map once per mount/bounds
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gisGrid.bounds[0], gisGrid.bounds[1], gisGrid.satelliteUrl, gisGrid.hillshadeUrl]);

  // Attach interactive click and hover listeners with latest store callbacks
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const handleClick = (e: maplibregl.MapLayerMouseEvent) => {
      const prop = e.features?.[0]?.properties;
      if (!prop) return;
      const r = Number(prop.row);
      const c = Number(prop.col);
      if (pickIgnitionMode && onSelectIgnition) {
        onSelectIgnition(r, c);
      } else {
        selectCell({ row: r, col: c });
      }
    };

    const handleMove = (e: maplibregl.MapLayerMouseEvent) => {
      const prop = e.features?.[0]?.properties;
      if (!prop) return;
      map.getCanvas().style.cursor = pickIgnitionMode ? 'crosshair' : 'pointer';
      const idx = Number(prop.idx);
      const r = Number(prop.row);
      const c = Number(prop.col);
      const st = Number(prop.st);
      setHover({
        row: r,
        col: c,
        risk: Number(prop.risk),
        elev: Math.round(gisGrid.elevation[idx] ?? 0),
        fuel: gisGrid.fuelLabels[idx] ?? 'Mixed Woodland',
        stateLabel: STATE_NAMES[st] ?? 'UNBURNED',
        x: e.point.x,
        y: e.point.y,
      });
    };

    const handleLeave = () => {
      map.getCanvas().style.cursor = '';
      setHover(null);
    };

    map.on('click', 'grid-fill-layer', handleClick);
    map.on('mousemove', 'grid-fill-layer', handleMove);
    map.on('mouseleave', 'grid-fill-layer', handleLeave);

    return () => {
      map.off('click', 'grid-fill-layer', handleClick);
      map.off('mousemove', 'grid-fill-layer', handleMove);
      map.off('mouseleave', 'grid-fill-layer', handleLeave);
    };
  }, [mapReady, pickIgnitionMode, onSelectIgnition, selectCell, gisGrid]);

  // Sync GeoJSON data & layer visibility on frame or toggle updates
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    (map.getSource('grid-cells') as maplibregl.GeoJSONSource | undefined)?.setData(gridGeoJson as never);
    (map.getSource('highlight-cells') as maplibregl.GeoJSONSource | undefined)?.setData(highlightGeoJson as never);
    (map.getSource('unit-paths') as maplibregl.GeoJSONSource | undefined)?.setData(unitLinesGeoJson as never);

    if (map.getLayer('esri-sat-layer')) {
      map.setLayoutProperty('esri-sat-layer', 'visibility', layers.onlineTiles ? 'visible' : 'none');
    }
    if (map.getLayer('offline-sat-layer')) {
      map.setLayoutProperty('offline-sat-layer', 'visibility', layers.satellite ? 'visible' : 'none');
    }
    if (map.getLayer('dem-hillshade-layer')) {
      map.setLayoutProperty('dem-hillshade-layer', 'visibility', layers.elevation ? 'visible' : 'none');
    }
    if (map.getLayer('grid-line-layer')) {
      map.setLayoutProperty('grid-line-layer', 'visibility', layers.grid ? 'visible' : 'none');
    }
    if (map.getLayer('dem-hillshade-layer')) {
      map.setPaintProperty('dem-hillshade-layer', 'raster-opacity', layers.satellite ? 0.34 : 0.88);
    }
  }, [mapReady, gridGeoJson, highlightGeoJson, unitLinesGeoJson, layers]);

  // Sync live resource markers
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];

    if (!layers.units || !currentFrame) return;

    for (const u of currentFrame.resources) {
      const el = document.createElement('div');
      el.className = `gis-unit-marker status-${u.status.toLowerCase()}`;
      el.innerHTML = `<span class="gis-unit-dot"></span><span class="gis-unit-tag">${u.id}</span>`;
      el.title = `${u.name} (${u.status}) · Cap ${u.capacityPct}%`;
      el.onclick = () => selectCell({ row: u.row, col: u.col });
      const marker = new maplibregl.Marker({ element: el, anchor: 'center' })
        .setLngLat([u.lon, u.lat])
        .addTo(map);
      markersRef.current.push(marker);
    }
  }, [mapReady, layers.units, currentFrame, selectCell]);

  if (webglError) {
    return (
      <div className="terrain terrain-fallback" data-testid="gis-map-fallback">
        <div>
          <strong>2D GIS Grid Fallback (64×64 · 100m)</strong>
          <p>{webglError}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="terrain" data-testid="gis-map-container">
      <div ref={containerRef} className="gis-map-canvas" />
      {hover && (
        <div
          className="gis-hover-tooltip"
          style={{
            left: Math.min(hover.x + 14, 520),
            top: Math.max(hover.y - 12, 48),
          }}
        >
          <div>
            <b>
              GRID {String(hover.row).padStart(2, '0')}-{String(hover.col).padStart(2, '0')}
            </b>{' '}
            <span>{hover.stateLabel}</span>
          </div>
          <small>
            RISK {hover.risk}/100 · ELEV {hover.elev}m · {hover.fuel}
          </small>
        </div>
      )}
      <div className="risk-legend">
        <span>RISK</span>
        <i className="leg-low" />
        <small>0</small>
        <i className="leg-mid" />
        <small>50</small>
        <i className="leg-high" />
        <small>80+</small>
        <span className="leg-sep">·</span>
        <i className="leg-fire" />
        <small>FIRE</small>
        <i className="leg-break" />
        <small>CONTAINED</small>
      </div>
      <div className="terrain-corner">
        {layers.onlineTiles
          ? 'ONLINE SATELLITE OVERLAY · FALLBACK TO BUNDLED 64×64 ORTHO'
          : 'OFFLINE 64×64 GIS · BUNDLED 100M ORTHO & DEM'}
      </div>
    </div>
  );
}
