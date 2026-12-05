"use client";

import { thumbnailUrl } from "@/lib/api";

/** Current view as fractions (0..1) of the slide's width and height. */
export type ViewBox = { left: number; top: number; right: number; bottom: number };

type Props = {
  slideId: string;
  slideWidth: number;
  slideHeight: number;
  box: ViewBox | null;
  onNavigate: (fx: number, fy: number) => void; // fractions of width / height
};

const MAX_WIDTH = 200;
const MAX_HEIGHT = 160;

/**
 * Small whole-slide overview in the corner. Shows the thumbnail, a box for
 * the area currently on screen, and moves the main view on click.
 */
export default function MiniMap({ slideId, slideWidth, slideHeight, box, onNavigate }: Props) {
  // Keep the slide's aspect ratio inside a 200 x 160 px area.
  const scale = Math.min(MAX_WIDTH / slideWidth, MAX_HEIGHT / slideHeight);
  const width = Math.round(slideWidth * scale);
  const height = Math.round(slideHeight * scale);

  const clamp = (v: number) => Math.min(1, Math.max(0, v));

  return (
    <div
      className="minimap"
      style={{ width, height }}
      onClick={(event) => {
        const rect = event.currentTarget.getBoundingClientRect();
        onNavigate((event.clientX - rect.left) / rect.width, (event.clientY - rect.top) / rect.height);
      }}
      title="Click to move the view"
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={thumbnailUrl(slideId, 256)} alt="" width={width} height={height} draggable={false} />
      {box && (
        <div
          className="minimap-box"
          style={{
            left: `${clamp(box.left) * 100}%`,
            top: `${clamp(box.top) * 100}%`,
            width: `${(clamp(box.right) - clamp(box.left)) * 100}%`,
            height: `${(clamp(box.bottom) - clamp(box.top)) * 100}%`,
          }}
        />
      )}
    </div>
  );
}
