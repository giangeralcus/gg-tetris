import { Board } from "./components/Board";
import { Controls } from "./components/Controls";
import { PauseIcon, PlayIcon } from "./components/Icons";
import { MobileStats, PieceRail, StatsRail } from "./components/StatsRail";
import { useTetris } from "./game/useTetris";
import type { GameMode } from "./game/engine";

function ModeSwitch({
  mode,
  onChange,
  className = "",
}: {
  mode: GameMode;
  onChange: (mode: GameMode) => void;
  className?: string;
}) {
  return (
    <div className={`mode-switch ${className}`} aria-label="Pilih mode game">
      {(["KAMU", "BOT"] as const).map((item) => (
        <button
          type="button"
          key={item}
          aria-pressed={mode === item}
          onClick={() => onChange(item)}
        >
          {item}
        </button>
      ))}
    </div>
  );
}

export function App() {
  const { state, dispatch } = useTetris();

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="gg-tetris">
          <img src="/assets/icon-192.png" alt="" />
          <span>gg-tetris</span>
        </a>
        <ModeSwitch
          mode={state.mode}
          className="mode-switch--desktop"
          onChange={(mode) => dispatch({ type: "SET_MODE", mode })}
        />
        <button
          type="button"
          className="pause-button"
          onClick={() => dispatch({ type: "TOGGLE_PAUSE" })}
          disabled={state.over}
        >
          {state.paused ? <PlayIcon /> : <PauseIcon />}
          <span>{state.paused ? "LANJUT" : "JEDA"}</span>
        </button>
      </header>

      <main className="game-main">
        <MobileStats state={state} />
        <div className="game-layout">
          <Board state={state} />
          <PieceRail state={state} />
          <StatsRail state={state} />
        </div>
        <Controls dispatch={dispatch} mode={state.mode} />
        {state.over ? (
          <button type="button" className="restart-button" onClick={() => dispatch({ type: "RESET" })}>
            Main lagi
          </button>
        ) : null}
      </main>
    </div>
  );
}
