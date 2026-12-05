/**
 * Typed access to the backend API.
 * All network calls of the frontend go through this file.
 */

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type SlideSummary = { id: string };

export type Level = {
  index: number; // 0 = coarsest level
  wsi_level: number;
  width: number;
  height: number;
  downsample: number;
  tile_width: number;
  tile_height: number;
};

export type SlideInfo = {
  id: string;
  width: number;
  height: number;
  mpp: number | null; // microns per pixel at full resolution
  levels: Level[];
};

/** GeoJSON polygon in full-resolution image pixels (x to the right, y down). */
export type GeoJsonPolygon = { type: "Polygon"; coordinates: number[][][] };

export type Annotation = {
  id: number;
  slide_id: string;
  label: string;
  geometry: GeoJsonPolygon;
  area_mm2: number;
  created_at: string;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, init);
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      // body was not JSON; keep the status text
    }
    throw new Error(detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

const enc = encodeURIComponent;

export const listSlides = () => request<SlideSummary[]>("/api/slides");

export const getSlide = (slideId: string) => request<SlideInfo>(`/api/slides/${enc(slideId)}`);

export const thumbnailUrl = (slideId: string, size = 512) =>
  `${API_URL}/api/slides/${enc(slideId)}/thumbnail.jpg?size=${size}`;

export const tileUrl = (slideId: string, level: number, col: number, row: number) =>
  `${API_URL}/api/slides/${enc(slideId)}/tiles/${level}/${col}/${row}.jpg`;

export const listAnnotations = (slideId: string) =>
  request<Annotation[]>(`/api/slides/${enc(slideId)}/annotations`);

export const createAnnotation = (
  slideId: string,
  body: { label: string; geometry: GeoJsonPolygon; area_mm2: number },
) =>
  request<Annotation>(`/api/slides/${enc(slideId)}/annotations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export const deleteAnnotation = (annotationId: number) =>
  request<void>(`/api/annotations/${annotationId}`, { method: "DELETE" });
