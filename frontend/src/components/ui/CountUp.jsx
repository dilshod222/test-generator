import { useEffect, useState } from "react";

// Raqam 0 dan qiymatgacha sanab chiqadi
export default function CountUp({ value = 0, duration = 900 }) {
  const [shown, setShown] = useState(0);

  useEffect(() => {
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

    if (reduce || !value) {
      setShown(value);
      return undefined;
    }

    let frame;
    let start;

    const step = (time) => {
      if (start == null) start = time;
      const progress = Math.min((time - start) / duration, 1);
      setShown(Math.round(value * (1 - Math.pow(1 - progress, 3))));
      if (progress < 1) frame = requestAnimationFrame(step);
    };

    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [value, duration]);

  return <>{shown}</>;
}
