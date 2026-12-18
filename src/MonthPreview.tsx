import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, ChevronLeft, ChevronRight } from "lucide-react";

export function MonthPreview() {
  const today = new Date();
  const [offset, setOffset] = useState(0);
  const start = new Date(today.getFullYear(), today.getMonth() + offset, 1);
  const heading = start.toLocaleDateString("en-GB", {
    month: "long",
    year: "numeric",
  });
  const count = new Date(
    start.getFullYear(),
    start.getMonth() + 1,
    0,
  ).getDate();
  const month =
    start.getFullYear() + "-" + String(start.getMonth() + 1).padStart(2, "0");
  return (
    <div className="monthPreview">
      <section>
        <h2 aria-live="polite">{heading}</h2>
        <button
          aria-label="Show previous month"
          onClick={() => setOffset((n) => n - 1)}
        >
          <ChevronLeft />
        </button>
        <button
          aria-label="Show next month"
          onClick={() => setOffset((n) => n + 1)}
        >
          <ChevronRight />
        </button>
      </section>
      <div className="dates">
        {["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"].map((d) => (
          <small key={d}>{d}</small>
        ))}
        {Array.from({ length: count }, (_, i) => (
          <span
            key={i}
            style={
              i === 0
                ? { gridColumnStart: ((start.getDay() + 6) % 7) + 1 }
                : undefined
            }
            aria-current={
              !offset && i + 1 === today.getDate() ? "date" : undefined
            }
          >
            {i + 1}
          </span>
        ))}
      </div>
      <section>
        <Link to={"/calendar?month=" + month}>
          Open calendar <ArrowUpRight />
        </Link>
        {offset !== 0 && <button onClick={() => setOffset(0)}>Today</button>}
      </section>
    </div>
  );
}
