"use client";

import { useEffect, useState } from "react";
import { API_URL, listSlides, type SlideSummary } from "@/lib/api";

type Props = {
  selectedId: string | null;
  onSelect: (slideId: string) => void;
};

export default function SlideList({ selectedId, onSelect }: Props) {
  const [slides, setSlides] = useState<SlideSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listSlides()
      .then(setSlides)
      .catch((err: Error) => setError(err.message));
  }, []);

  if (error) {
    return (
      <p className="sidebar-message error">
        Backend not reachable at {API_URL} ({error}). Is it running?
      </p>
    );
  }
  if (!slides) return <p className="sidebar-message">Loading slides…</p>;

  return (
    <nav className="slide-list" aria-label="Slides">
      <p className="slide-count">{slides.length} slides in storage</p>
      <ul>
        {slides.map((slide) => (
          <li key={slide.id}>
            <button
              className={slide.id === selectedId ? "slide-item active" : "slide-item"}
              onClick={() => onSelect(slide.id)}
            >
              {slide.id}
            </button>
          </li>
        ))}
      </ul>
    </nav>
  );
}
