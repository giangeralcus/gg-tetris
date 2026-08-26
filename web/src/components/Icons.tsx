import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement>;

const base = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2.2,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
};

export function ArrowLeftIcon(props: IconProps) {
  return <svg {...base} {...props}><path d="M19 12H5M11 6l-6 6 6 6" /></svg>;
}

export function ArrowRightIcon(props: IconProps) {
  return <svg {...base} {...props}><path d="M5 12h14M13 6l6 6-6 6" /></svg>;
}

export function ArrowDownIcon(props: IconProps) {
  return <svg {...base} {...props}><path d="M12 5v14M6 13l6 6 6-6" /></svg>;
}

export function RotateIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M20 11a8 8 0 1 0-2.34 5.66" />
      <path d="M20 5v6h-6" />
    </svg>
  );
}

export function DropIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 3v11M7 9l5 5 5-5" />
      <path d="M5 18v3h14v-3" />
    </svg>
  );
}

export function HoldIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M7 7h10v10H7z" />
      <path d="M4 10V4h6M20 14v6h-6" />
    </svg>
  );
}

export function PauseIcon(props: IconProps) {
  return <svg {...base} {...props}><path d="M8 5v14M16 5v14" /></svg>;
}

export function PlayIcon(props: IconProps) {
  return <svg {...base} {...props}><path d="m8 5 11 7-11 7z" /></svg>;
}
