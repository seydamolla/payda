import { useState, useEffect, type CSSProperties } from "react";
import { Pause, Play } from "lucide-react";
import "../styles/scenery.css";

export function useMotion() {
  const [paused, setPaused] = useState(true);
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    const query = matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => {
      setReduced(query.matches);
      let saved = false;
      try {
        saved = localStorage.getItem("payda:pause") === "1";
      } catch {}
      setPaused(query.matches || saved);
    };
    sync();
    query.addEventListener("change", sync);
    return () => query.removeEventListener("change", sync);
  }, []);
  useEffect(() => {
    document.documentElement.toggleAttribute("data-quiet", paused);
  }, [paused]);
  return {
    paused,
    reduced,
    toggle() {
      try {
        localStorage.setItem("payda:pause", paused ? "0" : "1");
      } catch {}
      setPaused(!paused);
    },
  };
}

export function MotionButton({
  motion,
}: {
  motion: ReturnType<typeof useMotion>;
}) {
  const label = motion.paused ? "Hareketi başlat" : "Hareketi durdur";
  return motion.reduced ? null : (
    <button
      type="button"
      className="motionControl"
      aria-label={label}
      title={label}
      onClick={motion.toggle}
    >
      {motion.paused ? <Play /> : <Pause />}
    </button>
  );
}

export function Scenery({ motion }: { motion: ReturnType<typeof useMotion> }) {
  return (
    <>
      <div className="landscape" aria-hidden="true">
        <div className="panorama">
          <img
            src="/illustrations/kampus.webp"
            alt=""
            fetchPriority="high"
            width="2172"
            height="724"
          />
          <div className="lake">
            {Array.from({ length: 19 }, (_, i) => (
              <i
                key={i}
                style={{
                  left: ((i * 37) % 94) + "%",
                  top: ((i * 61) % 91) + "%",
                  animationDelay: -i * 0.53 + "s",
                }}
              />
            ))}
          </div>
          <span className="spine">
            <i />
          </span>
          <svg
            className="breeze"
            viewBox="0 0 2172 724"
            fill="none"
            strokeLinecap="round"
          >
            <path d="M2060 252Q1900 162 1760 237T1440 252Q1290 187 1170 270" />
            <path d="M1840 228Q1610 344 1470 280T1140 303" />
            <path d="M2050 460Q1920 636 1500 576T1120 652" />
          </svg>
          {[79, 89, 72, 94, 82, 67, 88, 97, 77, 86, 93, 74].map((x, i) => (
            <span
              className="drift"
              key={i}
              style={
                {
                  left: x + "%",
                  top: ((i * 7) % 15) + "%",
                  animationDelay: -i * 2.17 + "s",
                  animationDuration: 7 + (i % 5) + "s",
                  "--size": 0.64 + ((i * 3) % 7) * 0.13 + "%",
                } as CSSProperties
              }
            >
              <i />
            </span>
          ))}
        </div>
      </div>
      <MotionButton motion={motion} />
    </>
  );
}
