"use client";

import { useState } from "react";
import type { Annotation } from "@/lib/api";

export type DrawMode = "polygon" | "freehand";

type Props = {
  annotations: Annotation[];
  drawing: boolean;
  drawMode: DrawMode;
  pendingAreaMm2: number | null;
  message: string | null;
  onToggleDrawing: () => void;
  onDrawModeChange: (mode: DrawMode) => void;
  onSavePending: (label: string) => void;
  onCancelPending: () => void;
  onZoomTo: (annotation: Annotation) => void;
  onDelete: (annotation: Annotation) => void;
};

/** Shows small areas in µm², larger ones in mm². */
export function formatArea(areaMm2: number): string {
  if (areaMm2 < 0.01) return `${Math.round(areaMm2 * 1_000_000).toLocaleString()} µm²`;
  return `${areaMm2.toFixed(3)} mm²`;
}

function PendingForm({
  suggestedLabel,
  areaMm2,
  onSave,
  onCancel,
}: {
  suggestedLabel: string;
  areaMm2: number;
  onSave: (label: string) => void;
  onCancel: () => void;
}) {
  const [label, setLabel] = useState(suggestedLabel);
  return (
    <form
      className="pending-form"
      onSubmit={(event) => {
        event.preventDefault();
        if (label.trim()) onSave(label.trim());
      }}
    >
      <p>
        New region: <strong>{formatArea(areaMm2)}</strong>
      </p>
      <input value={label} onChange={(e) => setLabel(e.target.value)} aria-label="Label" autoFocus />
      <div className="row">
        <button type="submit" className="button primary">Save</button>
        <button type="button" className="button" onClick={onCancel}>Discard</button>
      </div>
    </form>
  );
}

export default function AnnotationPanel(props: Props) {
  const { annotations, drawing, drawMode, pendingAreaMm2, message } = props;

  return (
    <div className="panel">
      <button
        className={drawing ? "button danger wide" : "button primary wide"}
        onClick={props.onToggleDrawing}
        disabled={pendingAreaMm2 !== null}
      >
        {drawing ? "Cancel drawing" : "Draw region"}
      </button>

      <div className="mode-switch" role="group" aria-label="Drawing mode">
        {(["polygon", "freehand"] as const).map((mode) => (
          <button
            key={mode}
            className={mode === drawMode ? "mode active" : "mode"}
            onClick={() => props.onDrawModeChange(mode)}
          >
            {mode === "polygon" ? "Polygon" : "Freehand"}
          </button>
        ))}
      </div>

      {drawing && (
        <p className="hint">
          {drawMode === "polygon"
            ? "Click to add points. Double-click to finish."
            : "Press and drag around the region. Release to finish."}
        </p>
      )}

      {pendingAreaMm2 !== null && (
        <PendingForm
          suggestedLabel={`Region ${annotations.length + 1}`}
          areaMm2={pendingAreaMm2}
          onSave={props.onSavePending}
          onCancel={props.onCancelPending}
        />
      )}

      {message && <p className="hint error">{message}</p>}

      <h2>Annotations ({annotations.length})</h2>
      {annotations.length === 0 ? (
        <p className="hint">No regions yet.</p>
      ) : (
        <ul className="annotation-list">
          {annotations.map((a) => (
            <li key={a.id}>
              <button className="link" onClick={() => props.onZoomTo(a)} title="Zoom to region">
                {a.label}
              </button>
              <span className="area">{formatArea(a.area_mm2)}</span>
              <button className="delete" onClick={() => props.onDelete(a)} aria-label={`Delete ${a.label}`}>
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
