import {
  Children,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  ChevronLeft,
  ChevronRight,
  LayoutGrid,
  Orbit as OrbitIcon,
} from "lucide-react";
import "../styles/orbit.css";

// The outermost card travels behind the row before reappearing at the other end.
function pose(index: number, center: number, count: number, compact: boolean) {
  const limit = (count - 1) / 2;
  const d = index - center - count * Math.round((index - center) / count);
  const distance = Math.abs(d);
  const returning = Math.max(0, (distance - limit) * 2);
  const arc = Math.min(distance, limit);
  const x = Math.sign(d) * arc * (1 - returning * returning);
  const depth = (compact ? 165 : 88) * arc + returning * 390;
  const step = compact ? 86 : 109 + arc * 2;
  const angle = x * (compact ? 19 : 3);
  return {
    transform:
      "translate3d(" +
      x * step +
      "%," +
      (arc * -2 - returning * 6) +
      "%," +
      -depth +
      "px) rotateY(" +
      angle +
      "deg)",
    zIndex: String(Math.round(100 - distance * 30)),
    opacity: String(1 - returning * 0.66),
  };
}
const compactQuery =
  "(max-width: 900px), (max-width: 1000px) and (max-height: 510px)";

export function Orbit({
  children,
  paused,
  reduced,
  label,
  autoplay = true,
  controls,
}: {
  children: ReactNode;
  paused: boolean;
  reduced: boolean;
  label: string;
  autoplay?: boolean;
  controls?: ReactNode;
}) {
  const items = Children.toArray(children);
  const count = items.length;
  const [compact, setCompact] = useState(
    () =>
      typeof window !== "undefined" && window.matchMedia(compactQuery).matches,
  );
  const [spin, setSpin] = useState(false);
  const grid = compact && !spin;
  useLayoutEffect(() => {
    const media = matchMedia(compactQuery);
    const sync = () => setCompact(media.matches);
    sync();
    media.addEventListener("change", sync);
    return () => media.removeEventListener("change", sync);
  }, []);
  const track = useRef<HTMLDivElement>(null);
  const center = useRef<number | null>(null);
  const [active, setActive] = useState(() => Math.floor((count - 1) / 2));
  const move = useRef((_by: number, _absolute?: boolean) => {});
  const pointer = useRef<number | null>(null);
  const dragged = useRef(false);

  useLayoutEffect(() => {
    const row = track.current!;
    const cards = Array.from(row.children) as HTMLElement[];
    if (grid) {
      cards.forEach((card) => card.removeAttribute("style"));
      pointer.current = null;
      dragged.current = false;
      move.current = () => {};
      return;
    }
    let visible = false;
    let timer = 0;
    let animations: Animation[] = [];
    const centered = () => (compact ? 0 : (count - 1) / 2);
    let current = center.current ?? centered();
    function render(next: number, duration = 0) {
      const start = current;
      current = next;
      center.current = next;
      animations.forEach((a) => a.cancel());
      animations = [];
      cards.forEach((card, i) => {
        const frame = (at: number) => pose(i, at, count, compact);
        Object.assign(card.style, frame(next));
        if (duration && !reduced && start !== next) {
          const steps = Math.ceil(Math.abs(next - start) * 36);
          const anim = card.animate(
            Array.from({ length: steps + 1 }, (_, j) =>
              frame(start + ((next - start) * j) / steps),
            ),
            {
              duration,
              easing: "cubic-bezier(.42,0,.22,1)",
            },
          );
          animations.push(anim);
        }
      });
      setActive(((Math.floor(next) % count) + count) % count);
    }
    function schedule() {
      clearTimeout(timer);
      if (
        !autoplay ||
        paused ||
        reduced ||
        !visible ||
        count < 2 ||
        document.hidden
      )
        return;
      timer = window.setTimeout(() => {
        if (
          !row.parentElement?.matches(":focus-within") &&
          !(matchMedia("(hover:hover)").matches && row.matches(":hover")) &&
          pointer.current === null &&
          !document.querySelector("dialog[open]")
        ) {
          render(current - 1, 1950);
        }
        schedule();
      }, 4200);
    }
    function place() {
      const offset = centered() % 1;
      render(Math.round(current - offset) + offset);
      schedule();
    }
    move.current = (by, absolute = false) => {
      const step = absolute ? by + (centered() % 1) - current : by;
      const delta = step - Math.round(step / count) * count;
      render(current + delta, 560);
      schedule();
    };
    place();
    const observer = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      schedule();
    });
    observer.observe(row);

    document.addEventListener("visibilitychange", schedule);
    return () => {
      clearTimeout(timer);
      observer.disconnect();
      animations.forEach((a) => a.cancel());

      document.removeEventListener("visibilitychange", schedule);
    };
  }, [count, paused, reduced, compact, grid, autoplay]);

  return (
    <div
      className={grid ? "orbit cardGrid" : "orbit"}
      role="group"
      aria-label={label}
      onKeyDown={(e) => {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
        e.preventDefault();
        const dir = e.key === "ArrowRight" ? 1 : -1;
        const buttons = Array.from(track.current!.querySelectorAll("button"));
        const i = buttons.indexOf(e.target as HTMLButtonElement);
        if (i < 0) move.current(dir);
        else buttons[(i + dir + count) % count].focus({ preventScroll: true });
      }}
    >
      <div className="orbitWindow">
        <div
          ref={track}
          className="track"
          onPointerDown={(e) => {
            if (grid || !e.isPrimary || e.button !== 0) return;
            pointer.current = e.clientX;
            dragged.current = false;
          }}
          onPointerMove={(e) => {
            if (
              pointer.current !== null &&
              e.isPrimary &&
              Math.abs(e.clientX - pointer.current) > 9
            ) {
              dragged.current = true;
              e.currentTarget.setPointerCapture(e.pointerId);
            }
          }}
          onPointerCancel={() => {
            pointer.current = null;
          }}
          onPointerLeave={(e) => {
            if (!e.currentTarget.hasPointerCapture(e.pointerId))
              pointer.current = null;
          }}
          onPointerUp={(e) => {
            if (pointer.current !== null && e.isPrimary) {
              const dx = e.clientX - pointer.current;
              if (Math.abs(dx) > 25) move.current(dx > 0 ? -1 : 1);
              pointer.current = null;
            }
          }}
          onClickCapture={(e) => {
            if (dragged.current && e.detail > 0) {
              e.preventDefault();
              e.stopPropagation();
            }
          }}
        >
          {items.map((item, i) => (
            <div
              key={i}
              className="orbitSlot"
              data-offset={
                ((i - active + count + Math.floor(count / 2)) % count) -
                Math.floor(count / 2)
              }
              onFocus={(e) => {
                if (
                  e.target.matches(":focus-visible") &&
                  matchMedia(
                    "(max-width: 900px), (max-width: 1000px) and (max-height: 510px)",
                  ).matches
                )
                  move.current(i, true);
              }}
              onPointerMove={(e) => {
                if (e.pointerType !== "mouse" || reduced || paused) return;
                const el = e.currentTarget;
                const rect = el.getBoundingClientRect();
                el.style.setProperty(
                  "--yaw",
                  ((e.clientX - rect.left) / rect.width - 0.5) * 18 + "deg",
                );
                el.style.setProperty(
                  "--pitch",
                  (0.5 - (e.clientY - rect.top) / rect.height) * 16 + "deg",
                );
              }}
              onPointerLeave={(e) => {
                e.currentTarget.style.removeProperty("--yaw");
                e.currentTarget.style.removeProperty("--pitch");
              }}
            >
              {item}
            </div>
          ))}
        </div>
      </div>
      <div className="orbitNav">
        {compact && (
          <button
            className="viewToggle"
            type="button"
            onClick={() => setSpin(!spin)}
          >
            {grid ? (
              <>
                <OrbitIcon />
                3B görünüm
              </>
            ) : (
              <>
                <LayoutGrid />
                Tümünü göster
              </>
            )}
          </button>
        )}
        {!grid && (
          <>
            <button
              type="button"
              aria-label="Önceki kart"
              onClick={() => move.current(-1)}
            >
              <ChevronLeft />
            </button>
            <div aria-hidden="true">
              {items.map((_, i) => (
                <i key={i} className={active === i ? "lit" : ""} />
              ))}
            </div>
            <button
              type="button"
              aria-label="Sonraki kart"
              onClick={() => move.current(1)}
            >
              <ChevronRight />
            </button>
          </>
        )}
        {(!compact || !grid) && controls}
      </div>
    </div>
  );
}
