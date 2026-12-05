"use client";

import dynamic from "next/dynamic";
import { useState } from "react";
import SlideList from "@/components/SlideList";

// OpenLayers needs the browser (window, document), so the viewer is never rendered on the server.
const SlideViewer = dynamic(() => import("@/components/SlideViewer"), {
  ssr: false,
  loading: () => <div className="viewer-empty">Loading viewer…</div>,
});

export default function Home() {
  const [selectedId, setSelectedId] = useState<string | null>(null);

  return (
    <main className="app">
      <aside className="sidebar">
        <header className="brand">
          <h1>Pathology Viewer</h1>
          <p>DICOM whole-slide images streamed from S3</p>
        </header>
        <SlideList selectedId={selectedId} onSelect={setSelectedId} />
      </aside>
      <section className="stage">
        {selectedId ? (
          <SlideViewer key={selectedId} slideId={selectedId} />
        ) : (
          <div className="viewer-empty">Choose a slide on the left.</div>
        )}
      </section>
    </main>
  );
}
