"use client";

import { useRef, useState, type ReactNode } from "react";

export type Slide = { key: string; label: string; content: ReactNode };

export function Carousel({ slides, ariaLabel }: { slides: Slide[]; ariaLabel: string }) {
  const trackRef = useRef<HTMLUListElement>(null);
  const [active, setActive] = useState(0);

  const goTo = (target: number) => {
    const index = Math.max(0, Math.min(slides.length - 1, target));
    setActive(index);
    const track = trackRef.current;
    const slide = track?.children[index] as HTMLElement | undefined;
    if (!track || !slide) return;
    const left = slide.getBoundingClientRect().left - track.getBoundingClientRect().left + track.scrollLeft;
    track.scrollTo({ left, behavior: "smooth" });
  };

  const onScroll = () => {
    const track = trackRef.current;
    if (!track) return;
    const trackLeft = track.getBoundingClientRect().left;
    let closest = 0;
    let nearest = Infinity;
    Array.from(track.children).forEach((child, i) => {
      const distance = Math.abs((child as HTMLElement).getBoundingClientRect().left - trackLeft);
      if (distance < nearest) {
        nearest = distance;
        closest = i;
      }
    });
    setActive(closest);
  };

  return (
    <div className="carousel">
      <ul ref={trackRef} className="carousel-track" aria-label={ariaLabel} onScroll={onScroll}>
        {slides.map((slide) => (
          <li key={slide.key} className="carousel-slide">
            {slide.content}
          </li>
        ))}
      </ul>
      <div className="carousel-controls">
        <button
          type="button"
          className="button secondary"
          aria-label="Previous slide"
          onClick={() => goTo(active - 1)}
          disabled={active === 0}
        >
          ←
        </button>
        <div className="carousel-dots">
          {slides.map((slide, i) => (
            <button
              key={slide.key}
              type="button"
              aria-label={`Show ${slide.label}`}
              aria-current={i === active ? "true" : undefined}
              onClick={() => goTo(i)}
            />
          ))}
        </div>
        <button
          type="button"
          className="button secondary"
          aria-label="Next slide"
          onClick={() => goTo(active + 1)}
          disabled={active === slides.length - 1}
        >
          →
        </button>
      </div>
    </div>
  );
}