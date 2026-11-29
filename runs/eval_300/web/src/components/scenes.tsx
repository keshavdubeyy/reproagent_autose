/* Signature graphics from the Mercury guide, drawn in SVG:
   Landscape: misty valley at dawn with one small workstation on the near ridge (its screen shows run progress).
   Orbit: luminous line-and-glow study whose bright arc is the share of bugs officially fixed. */

export function Landscape({ progress }: { progress: number }) {
  const p = Math.max(0, Math.min(1, progress))
  return (
    <svg className="absolute inset-0 h-full w-full" viewBox="0 0 1440 720" preserveAspectRatio="xMidYMax slice" aria-hidden="true">
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#171721" />
          <stop offset="0.32" stopColor="#272a42" />
          <stop offset="0.55" stopColor="#575c8a" />
          <stop offset="0.7" stopColor="#a497b8" />
          <stop offset="0.8" stopColor="#e6bfae" />
          <stop offset="0.86" stopColor="#f3d2b4" />
        </linearGradient>
        <radialGradient id="sun" cx="0.5" cy="0.8" r="0.45">
          <stop offset="0" stopColor="#ffe6c9" stopOpacity="0.75" />
          <stop offset="0.4" stopColor="#f2c3a6" stopOpacity="0.25" />
          <stop offset="1" stopColor="#f2c3a6" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="mist" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#dfe4f3" stopOpacity="0" />
          <stop offset="0.5" stopColor="#dfe4f3" stopOpacity="0.55" />
          <stop offset="1" stopColor="#dfe4f3" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="near" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#2a3a44" />
          <stop offset="0.35" stopColor="#1c2530" />
          <stop offset="1" stopColor="#171721" />
        </linearGradient>
        <linearGradient id="veil" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#000" stopOpacity="0.6" />
          <stop offset="0.4" stopColor="#000" stopOpacity="0.3" />
          <stop offset="1" stopColor="#000" stopOpacity="0" />
        </linearGradient>
        <radialGradient id="screen" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#cfe0ff" stopOpacity="0.55" />
          <stop offset="1" stopColor="#cfe0ff" stopOpacity="0" />
        </radialGradient>
        <filter id="soft" x="-10%" y="-50%" width="120%" height="200%"><feGaussianBlur stdDeviation="14" /></filter>
        <filter id="haze"><feGaussianBlur stdDeviation="3" /></filter>
      </defs>

      <rect width="1440" height="720" fill="url(#sky)" />
      <rect width="1440" height="720" fill="url(#sun)" />

      {/* far ranges, cool and hazy */}
      <path filter="url(#haze)" fill="#9097bd" opacity="0.75"
        d="M0 470 C120 440 210 452 320 430 C420 410 520 440 610 428 C700 416 760 400 860 418 C960 436 1060 412 1160 420 C1260 428 1350 410 1440 424 V720 H0Z" />
      <g className="m-drift"><rect x="-60" y="430" width="1560" height="70" fill="url(#mist)" filter="url(#soft)" /></g>
      <path fill="#6a719d" opacity="0.9"
        d="M0 505 C90 486 180 470 280 480 C380 490 450 466 560 470 C660 474 720 492 820 486 C930 478 1010 458 1120 470 C1230 482 1330 470 1440 478 V720 H0Z" />
      {/* valley floor with a winding river catching the light */}
      <path fill="#3e4c66" d="M0 540 C200 520 380 530 560 526 C760 522 900 536 1080 528 C1250 520 1360 530 1440 528 V720 H0Z" />
      <path fill="none" stroke="#e9ddd8" strokeOpacity="0.55" strokeWidth="3" strokeLinecap="round"
        d="M380 600 C520 560 640 590 700 560 C760 532 860 548 960 536 C1040 527 1110 534 1180 530" />
      <path fill="none" stroke="#fff" strokeOpacity="0.25" strokeWidth="8" filter="url(#haze)"
        d="M520 585 C600 572 650 580 700 560 C760 532 860 548 960 536" />
      <g className="m-drift" style={{ animationDuration: "26s" }}>
        <rect x="-60" y="505" width="1560" height="60" fill="url(#mist)" filter="url(#soft)" opacity="0.8" />
      </g>
      {/* forest line in cyan shadow */}
      <path fill="#263845" opacity="0.95"
        d="M0 560 l14 -16 l10 12 l12 -20 l12 18 l10 -10 l14 16 l12 -22 l12 20 l10 -8 l14 14 l12 -18 l12 16 l10 -12 l12 18 L190 566 C260 572 320 604 380 650 V720 H0Z" />
      <path fill="#263845" opacity="0.95"
        d="M1440 552 l-14 -18 l-10 12 l-12 -22 l-12 18 l-10 -10 l-14 18 l-12 -20 l-12 18 l-10 -8 l-14 14 l-12 -16 l-12 14 L1250 560 C1180 572 1120 604 1060 650 V720 H1440Z" />
      {/* near grassy ridge */}
      <path fill="url(#near)" d="M0 640 C180 612 360 600 560 606 C660 609 700 598 760 596 C900 592 1060 610 1220 622 C1320 630 1390 640 1440 644 V720 H0Z" />

      {/* the workstation: desk, chair, laptop whose screen shows the run's progress */}
      <g transform="translate(720 600)">
        <ellipse cx="0" cy="2" rx="78" ry="6" fill="#0b0d14" opacity="0.55" filter="url(#haze)" />
        <ellipse cx="0" cy="-34" rx="70" ry="38" fill="url(#screen)" className="m-breathe" />
        {/* chair */}
        <path d="M-58 -2 v-26 M-38 -2 v-26 M-60 -28 h24 M-58 -28 v-26 q0 -4 4 -4 h12 q4 0 4 4 v26" stroke="#0e1119" strokeWidth="3.2" fill="none" strokeLinecap="round" />
        {/* desk */}
        <rect x="-44" y="-36" width="96" height="4" rx="1.5" fill="#d9cfc7" />
        <rect x="-44" y="-32" width="96" height="2" fill="#7c726f" opacity="0.6" />
        <path d="M-40 -32 V0 M48 -32 V0" stroke="#0e1119" strokeWidth="3" strokeLinecap="round" />
        {/* laptop */}
        <path d="M-4 -36 h42 l-3 -2 h-36 z" fill="#4b4f62" />
        <rect x="1" y="-62" width="32" height="24" rx="1.5" fill="#1b1d2b" stroke="#6e7290" strokeWidth="0.8" />
        <rect x="3" y="-60" width="28" height="20" rx="0.8" fill="#dfe7ff" opacity="0.9" />
        <rect x="6" y="-52" width="22" height="2.4" rx="1.2" fill="#b9c3f2" />
        <rect x="6" y="-52" width={22 * p} height="2.4" rx="1.2" fill="#5266eb" />
        <rect x="6" y="-57" width="12" height="1.6" rx="0.8" fill="#8b93c4" />
        <rect x="6" y="-47" width="16" height="1.4" rx="0.7" fill="#b9c3f2" />
        {/* mug */}
        <rect x="-28" y="-42" width="6" height="6" rx="1" fill="#ede4dc" />
      </g>

      <rect width="1440" height="720" fill="url(#veil)" />
    </svg>
  )
}

/* fraction: officially fixed / total; doneFrac: done / total */
export function Orbit({ fraction, doneFrac }: { fraction: number; doneFrac: number }) {
  const cx = 248, cy = 300, r = 150, c = 2 * Math.PI * r
  const arc = (f: number) => `${Math.max(f * c, 0.01)} ${c}`
  const end = (f: number) => {
    const a = -Math.PI / 2 + 2 * Math.PI * f
    return [cx + r * Math.cos(a), cy + r * Math.sin(a)]
  }
  const [fx, fy] = end(fraction)
  const [dx, dy] = end(doneFrac)
  return (
    <svg viewBox="0 0 496 600" className="absolute inset-0 h-full w-full" aria-hidden="true">
      <defs>
        <radialGradient id="o-glow" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#d8f1ff" stopOpacity="0.14" />
          <stop offset="0.6" stopColor="#b8d6ff" stopOpacity="0.05" />
          <stop offset="1" stopColor="#b8d6ff" stopOpacity="0" />
        </radialGradient>
        <filter id="o-b8" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="8" /></filter>
        <filter id="o-b16" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="16" /></filter>
      </defs>
      <circle cx={cx} cy={cy} r="230" fill="url(#o-glow)" />
      <g fill="none" stroke="#ededf3">
        <ellipse cx={cx} cy={cy} rx="220" ry="70" opacity="0.15" transform={`rotate(-18 ${cx} ${cy})`} />
        <ellipse cx={cx} cy={cy} rx="200" ry="96" opacity="0.12" transform={`rotate(24 ${cx} ${cy})`} />
        <ellipse cx={cx} cy={cy} rx="186" ry="186" opacity="0.1" />
        <ellipse cx={cx} cy={cy} rx="120" ry="120" opacity="0.18" strokeDasharray="1 5" />
      </g>
      {/* track, done arc (faint) and fixed arc (luminous, with a blurred duplicate underneath) */}
      <circle cx={cx} cy={cy} r={r} fill="none" stroke="#ededf3" strokeOpacity="0.1" strokeWidth="2" />
      <circle cx={cx} cy={cy} r={r} fill="none" stroke="#9fb0ff" strokeOpacity="0.35" strokeWidth="2"
        strokeDasharray={arc(doneFrac)} transform={`rotate(-90 ${cx} ${cy})`} strokeLinecap="round" />
      <circle cx={cx} cy={cy} r={r} fill="none" stroke="#cfe0ff" strokeWidth="10" strokeOpacity="0.6" filter="url(#o-b16)"
        strokeDasharray={arc(fraction)} transform={`rotate(-90 ${cx} ${cy})`} />
      <circle cx={cx} cy={cy} r={r} fill="none" stroke="#ededf3" strokeWidth="2.5"
        strokeDasharray={arc(fraction)} transform={`rotate(-90 ${cx} ${cy})`} strokeLinecap="round" />
      <circle cx={fx} cy={fy} r="10" fill="#ededf3" opacity="0.5" filter="url(#o-b8)" />
      <circle cx={fx} cy={fy} r="5" fill="#ededf3" />
      <circle cx={dx} cy={dy} r="4" fill="#9fb0ff" opacity="0.8" />
      <circle cx={cx + 220 * Math.cos(-0.9)} cy={cy + 70 * Math.sin(-0.9) - 40} r="4" fill="#ededf3" opacity="0.7" />
    </svg>
  )
}
