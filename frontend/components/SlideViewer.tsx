"use client";

/**
 * Whole-slide viewer built on OpenLayers.
 *
 * The slide is treated like a map whose coordinates are full-resolution pixels.
 * Map y points up and image rows point down, so the slide sits below y = 0:
 * extent = [0, -height, width, 0]. Stored annotations use normal image
 * coordinates (y down); they are flipped when drawn and when saved.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import OlMap from "ol/Map";
import View from "ol/View";
import Feature, { type FeatureLike } from "ol/Feature";
import Projection from "ol/proj/Projection";
import TileGrid from "ol/tilegrid/TileGrid";
import TileLayer from "ol/layer/Tile";
import TileImage from "ol/source/TileImage";
import VectorLayer from "ol/layer/Vector";
import VectorSource from "ol/source/Vector";
import Draw from "ol/interaction/Draw";
import GeoJSON from "ol/format/GeoJSON";
import { defaults as defaultControls, ScaleLine, ZoomToExtent } from "ol/control";
import { Fill, Stroke, Style, Text } from "ol/style";
import type Geometry from "ol/geom/Geometry";
import type Polygon from "ol/geom/Polygon";
import "ol/ol.css";

import AnnotationPanel, { formatArea, type DrawMode } from "./AnnotationPanel";
import MiniMap, { type ViewBox } from "./MiniMap";
import {
  createAnnotation,
  deleteAnnotation,
  getSlide,
  listAnnotations,
  tileUrl,
  type Annotation,
  type GeoJsonPolygon,
  type SlideInfo,
} from "@/lib/api";

type Status =
  | { state: "loading" }
  | { state: "ready"; info: SlideInfo }
  | { state: "error"; message: string };

type Pending = { geometry: GeoJsonPolygon; areaMm2: number };

const geojson = new GeoJSON();

/** Map geometry (y up) -> GeoJSON in image pixels (y down). */
function toImageGeoJson(polygon: Polygon): GeoJsonPolygon {
  const copy = polygon.clone();
  copy.scale(1, -1, [0, 0]);
  return geojson.writeGeometryObject(copy) as unknown as GeoJsonPolygon;
}

/** GeoJSON in image pixels (y down) -> map geometry (y up). */
function toMapGeometry(polygon: GeoJsonPolygon): Geometry {
  const geometry = geojson.readGeometry(polygon);
  if (!geometry) throw new Error("Invalid annotation geometry");
  geometry.scale(1, -1, [0, 0]);
  return geometry;
}

function annotationStyle(feature: FeatureLike): Style {
  const pending = feature.get("pending") === true;
  const color = pending ? "#f59e0b" : "#16a34a";
  return new Style({
    stroke: new Stroke({ color, width: 2, lineDash: pending ? [6, 4] : undefined }),
    fill: new Fill({ color: pending ? "rgba(245, 158, 11, 0.15)" : "rgba(22, 163, 74, 0.15)" }),
    text: new Text({
      text: `${feature.get("label")} · ${formatArea(feature.get("area"))}`,
      font: "600 13px system-ui, sans-serif",
      fill: new Fill({ color: "#0f172a" }),
      stroke: new Stroke({ color: "#ffffff", width: 3 }),
      overflow: true,
    }),
  });
}

export default function SlideViewer({ slideId }: { slideId: string }) {
  const mapDiv = useRef<HTMLDivElement>(null);
  const mapRef = useRef<OlMap | null>(null);
  const vectorSource = useMemo(() => new VectorSource(), []);

  const [status, setStatus] = useState<Status>({ state: "loading" });
  const [annotations, setAnnotations] = useState<Annotation[]>([]);
  const [drawing, setDrawing] = useState(false);
  const [drawMode, setDrawMode] = useState<DrawMode>("polygon");
  const [pending, setPending] = useState<Pending | null>(null);
  const [magnification, setMagnification] = useState<number | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [viewBox, setViewBox] = useState<ViewBox | null>(null);

  const info = status.state === "ready" ? status.info : null;

  // 1. Load slide info and its annotations.
  useEffect(() => {
    let cancelled = false;
    getSlide(slideId)
      .then((slide) => !cancelled && setStatus({ state: "ready", info: slide }))
      .catch((err: Error) => !cancelled && setStatus({ state: "error", message: err.message }));
    listAnnotations(slideId)
      .then((items) => !cancelled && setAnnotations(items))
      .catch(() => !cancelled && setMessage("Could not load annotations."));
    return () => {
      cancelled = true;
    };
  }, [slideId]);

  // 2. Build the OpenLayers map once the slide info is known.
  useEffect(() => {
    if (!info || !mapDiv.current) return;
    const { width, height, mpp, levels } = info;
    const extent = [0, -height, width, 0];

    const projection = new Projection({
      code: `slide:${info.id}`,
      units: "pixels",
      extent,
      metersPerUnit: mpp ? mpp * 1e-6 : undefined, // lets the scale bar show real µm / mm
    });

    // The slide's own pyramid: one resolution (= downsample) and tile size per level, coarsest first.
    const tileGrid = new TileGrid({
      extent,
      origin: [0, 0],
      resolutions: levels.map((level) => level.downsample),
      tileSizes: levels.map((level) => [level.tile_width, level.tile_height]),
    });

    const tileSource = new TileImage({
      projection,
      tileGrid,
      tileUrlFunction: ([z, x, y]) => tileUrl(info.id, z, x, y),
    });
    // extent clips drawing to the slide, so padded edge tiles don't spill over.
    const tileLayer = new TileLayer({ source: tileSource, extent });

    const view = new View({
      projection,
      extent,
      constrainOnlyCenter: true,
      showFullExtent: true,
      // Allow zooming out until the whole slide fits on screen, even if the coarsest level is still large.
      maxResolution: Math.max(levels[0].downsample * 2, Math.max(width, height) / 256),
      minResolution: 0.25, // up to 4x digital zoom beyond full resolution
    });

    const controls = defaultControls({ rotate: false, attribution: false }).extend([
      new ZoomToExtent({ extent, label: "⤢", tipLabel: "Fit whole slide" }),
      ...(mpp ? [new ScaleLine({ units: "metric", minWidth: 100 })] : []),
    ]);

    const map = new OlMap({
      target: mapDiv.current,
      layers: [tileLayer, new VectorLayer({ source: vectorSource, style: annotationStyle })],
      view,
      controls,
    });
    view.fit(extent, { padding: [24, 24, 24, 24] });
    // Fit again after the browser has finished the layout, in case the size changed.
    const frame = requestAnimationFrame(() => {
      map.updateSize();
      view.fit(extent, { padding: [24, 24, 24, 24] });
    });

    // Approximate microscope magnification: 0.25 µm/pixel on screen ≈ 40x.
    const updateMagnification = () => {
      const resolution = view.getResolution();
      if (resolution && mpp) setMagnification(10 / (mpp * resolution));
    };
    view.on("change:resolution", updateMagnification);
    updateMagnification();

    // Mini-map box: the visible area as fractions of the slide (map y is negative, so flip it).
    const updateViewBox = () => {
      const size = map.getSize();
      if (!size) return;
      const [minX, minY, maxX, maxY] = view.calculateExtent(size);
      setViewBox({ left: minX / width, top: -maxY / height, right: maxX / width, bottom: -minY / height });
    };
    map.on("moveend", updateViewBox);

    mapRef.current = map;
    return () => {
      cancelAnimationFrame(frame);
      view.un("change:resolution", updateMagnification);
      map.un("moveend", updateViewBox);
      map.setTarget(undefined);
      mapRef.current = null;
    };
  }, [info, vectorSource]);

  // 3. Draw saved annotations (and the unsaved one) on the vector layer.
  useEffect(() => {
    vectorSource.clear();
    for (const annotation of annotations) {
      const feature = new Feature({
        geometry: toMapGeometry(annotation.geometry),
        label: annotation.label,
        area: annotation.area_mm2,
      });
      feature.setId(annotation.id);
      vectorSource.addFeature(feature);
    }
    if (pending) {
      vectorSource.addFeature(
        new Feature({
          geometry: toMapGeometry(pending.geometry),
          label: "New region",
          area: pending.areaMm2,
          pending: true,
        }),
      );
    }
  }, [annotations, pending, vectorSource]);

  // 4. Drawing mode: polygon (click points) or freehand (drag).
  useEffect(() => {
    const map = mapRef.current;
    if (!drawing || !map || !info) return;
    const draw = new Draw({ type: "Polygon", freehand: drawMode === "freehand" });
    draw.on("drawend", (event) => {
      const polygon = event.feature.getGeometry() as Polygon;
      const areaPx = polygon.getArea(); // in full-resolution pixels²
      const areaMm2 = info.mpp ? (areaPx * info.mpp * info.mpp) / 1_000_000 : 0;
      setPending({ geometry: toImageGeoJson(polygon), areaMm2 });
      setDrawing(false);
    });
    map.addInteraction(draw);
    return () => {
      map.removeInteraction(draw);
    };
  }, [drawing, drawMode, info]);

  async function savePending(label: string) {
    if (!pending) return;
    try {
      const saved = await createAnnotation(slideId, {
        label,
        geometry: pending.geometry,
        area_mm2: pending.areaMm2,
      });
      setAnnotations((previous) => [...previous, saved]);
      setPending(null);
      setMessage(null);
    } catch (err) {
      setMessage(`Could not save: ${(err as Error).message}`);
    }
  }

  async function removeAnnotation(annotation: Annotation) {
    try {
      await deleteAnnotation(annotation.id);
      setAnnotations((previous) => previous.filter((a) => a.id !== annotation.id));
    } catch (err) {
      setMessage(`Could not delete: ${(err as Error).message}`);
    }
  }

  function centerOn(fx: number, fy: number) {
    if (!info) return;
    mapRef.current?.getView().animate({ center: [fx * info.width, -fy * info.height], duration: 250 });
  }

  function zoomTo(annotation: Annotation) {
    const extent = toMapGeometry(annotation.geometry).getExtent();
    mapRef.current?.getView().fit(extent, { padding: [80, 80, 80, 80], duration: 400 });
  }

  return (
    <div className="viewer">
      <div ref={mapDiv} className="viewer-map" />

      {status.state === "loading" && (
        <div className="viewer-overlay">
          <div className="spinner" />
          <p>Opening {slideId}…</p>
          <p className="hint">The first open reads the slide&apos;s headers from S3. Large slides can take up to ~30 s.</p>
        </div>
      )}

      {status.state === "error" && (
        <div className="viewer-overlay error">
          <p>Could not open {slideId}</p>
          <p className="hint">{status.message}</p>
        </div>
      )}

      {info && (
        <>
          <AnnotationPanel
            annotations={annotations}
            drawing={drawing}
            drawMode={drawMode}
            pendingAreaMm2={pending ? pending.areaMm2 : null}
            message={message}
            onToggleDrawing={() => setDrawing((value) => !value)}
            onDrawModeChange={setDrawMode}
            onSavePending={savePending}
            onCancelPending={() => setPending(null)}
            onZoomTo={zoomTo}
            onDelete={removeAnnotation}
          />
          <MiniMap
            slideId={info.id}
            slideWidth={info.width}
            slideHeight={info.height}
            box={viewBox}
            onNavigate={centerOn}
          />
          <div className="info-box">
            <strong>{info.id}</strong>
            <span>
              {info.width.toLocaleString()} × {info.height.toLocaleString()} px · {info.levels.length} levels
            </span>
            {info.mpp && <span>{info.mpp.toFixed(3)} µm/pixel</span>}
            {magnification && (
              <span>≈ {magnification >= 10 ? magnification.toFixed(0) : magnification.toFixed(1)}× magnification</span>
            )}
          </div>
        </>
      )}
    </div>
  );
}
