// OMR varaqdagi javob doiralari: loyihaning asosiy vizual motivi.

export function LogoMark({ size = 40 }) {
  return (
    <svg
      className="logo"
      width={size}
      height={size}
      viewBox="0 0 48 48"
      aria-hidden="true"
      focusable="false"
    >
      <circle className="logo__pulse" cx="24" cy="24" r="15" fill="none" stroke="var(--ink)" strokeWidth="2" />
      <circle className="logo__disc" cx="24" cy="24" r="15" fill="var(--ink)" />
      <path
        className="logo__check"
        d="M16.5 24.6l5 5.2 9.6-10.8"
        pathLength="1"
        fill="none"
        stroke="#fff"
        strokeWidth="3.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <g className="logo__orbit">
        <circle cx="24" cy="4.6" r="4" fill="var(--marker)" />
      </g>
    </svg>
  );
}

// Harflari birin-ketin sakrab chiqadigan nom
export function Wordmark({ lines = ["Test", "Generator"] }) {
  let n = 0;
  return (
    <span className="wm" aria-label={lines.join(" ")}>
      {lines.map((line) => (
        <span className="wm__line" key={line} aria-hidden="true">
          {line.split("").map((char) => (
            <span key={`${line}-${n}`} style={{ "--n": n++ }}>
              {char}
            </span>
          ))}
        </span>
      ))}
    </span>
  );
}

export function Bubble({ children, filled = false, tone, size = 28 }) {
  const classes = ["bubble"];
  if (filled) classes.push("bubble--filled");
  if (tone === "ink") classes.push("bubble--ink");

  return (
    <span className={classes.join(" ")} style={{ "--bubble-size": `${size}px` }}>
      {children}
    </span>
  );
}

export function BubbleRow({
  letters = ["A", "B", "C", "D"],
  filledIndex = -1,
  size = 28,
  className = "",
}) {
  return (
    <span className={`bubble-row ${className}`.trim()} aria-hidden="true">
      {letters.map((letter, index) => (
        <Bubble key={letter} size={size} filled={index === filledIndex}>
          {letter}
        </Bubble>
      ))}
    </span>
  );
}
