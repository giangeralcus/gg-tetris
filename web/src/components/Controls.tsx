import { useEffect, useRef, type ReactNode } from "react";
import type { GameAction, GameMode } from "../game/engine";
import {
  ArrowDownIcon,
  ArrowLeftIcon,
  ArrowRightIcon,
  DropIcon,
  HoldIcon,
  RotateIcon,
} from "./Icons";

interface ControlProps {
  label: string;
  icon: ReactNode;
  action: () => void;
  repeat?: boolean;
  wide?: boolean;
}

function ControlButton({ label, icon, action, repeat = false, wide = false }: ControlProps) {
  const timers = useRef<number[]>([]);

  const stop = () => {
    timers.current.forEach((timer) => window.clearTimeout(timer));
    timers.current = [];
  };

  useEffect(() => stop, []);

  const start = () => {
    action();
    if (!repeat) return;
    const delay = window.setTimeout(() => {
      const interval = window.setInterval(action, 95);
      timers.current.push(interval);
    }, 260);
    timers.current.push(delay);
  };

  return (
    <button
      type="button"
      className={`control-button${wide ? " control-button--wide" : ""}`}
      aria-label={label}
      onPointerDown={start}
      onPointerUp={stop}
      onPointerCancel={stop}
      onPointerLeave={stop}
      onClick={(event) => {
        if (event.detail === 0) action();
      }}
    >
      {icon}
      <span>{label}</span>
    </button>
  );
}

export function Controls({
  dispatch,
  mode,
}: {
  dispatch: (action: GameAction) => void;
  mode: GameMode;
}) {
  return (
    <div className="controls" aria-label="Kontrol game">
      <div className="move-controls">
        <ControlButton label="Kiri" icon={<ArrowLeftIcon />} action={() => dispatch({ type: "MOVE", dx: -1 })} repeat />
        <ControlButton label="Turun" icon={<ArrowDownIcon />} action={() => dispatch({ type: "SOFT_DROP" })} repeat />
        <ControlButton label="Kanan" icon={<ArrowRightIcon />} action={() => dispatch({ type: "MOVE", dx: 1 })} repeat />
      </div>
      <div className="action-controls">
        <ControlButton label="Putar" icon={<RotateIcon />} action={() => dispatch({ type: "ROTATE" })} />
        <ControlButton label="Jatuhkan" icon={<DropIcon />} action={() => dispatch({ type: "HARD_DROP" })} wide />
        <ControlButton label="Simpan" icon={<HoldIcon />} action={() => dispatch({ type: "HOLD" })} />
      </div>
      <div className="mode-switch mode-switch--mobile" aria-label="Pilih mode">
        {(["KAMU", "BOT"] as const).map((item) => (
          <button
            type="button"
            key={item}
            aria-pressed={mode === item}
            onClick={() => dispatch({ type: "SET_MODE", mode: item })}
          >
            {item}
          </button>
        ))}
      </div>
    </div>
  );
}
