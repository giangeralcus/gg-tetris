import { useEffect, useReducer } from "react";
import { createGame, gameReducer, type GameAction } from "./engine";

const BEST_KEY = "gg-tetris:web-best:v1";

function loadBest(): number {
  try {
    const value = Number(window.localStorage.getItem(BEST_KEY));
    return Number.isFinite(value) && value > 0 ? value : 0;
  } catch {
    return 0;
  }
}

const KEY_ACTIONS: Record<string, GameAction> = {
  ArrowLeft: { type: "MOVE", dx: -1 },
  a: { type: "MOVE", dx: -1 },
  ArrowRight: { type: "MOVE", dx: 1 },
  d: { type: "MOVE", dx: 1 },
  ArrowDown: { type: "SOFT_DROP" },
  s: { type: "SOFT_DROP" },
  ArrowUp: { type: "ROTATE" },
  w: { type: "ROTATE" },
  " ": { type: "HARD_DROP" },
  c: { type: "HOLD" },
  p: { type: "TOGGLE_PAUSE" },
  r: { type: "RESET" },
};

export function useTetris() {
  const [state, dispatch] = useReducer(
    gameReducer,
    undefined,
    () => createGame(Date.now(), loadBest()),
  );

  useEffect(() => {
    try {
      window.localStorage.setItem(BEST_KEY, String(state.best));
    } catch {
      // Game tetap jalan jika penyimpanan browser diblokir.
    }
  }, [state.best]);

  useEffect(() => {
    if (state.paused || state.over || state.mode === "BOT") return undefined;
    const delay = Math.max(85, 720 - (state.level - 1) * 55);
    const timer = window.setInterval(() => dispatch({ type: "TICK" }), delay);
    return () => window.clearInterval(timer);
  }, [state.level, state.mode, state.over, state.paused]);

  useEffect(() => {
    if (state.paused || state.over || state.mode !== "BOT") return undefined;
    const timer = window.setInterval(() => dispatch({ type: "BOT_STEP" }), 360);
    return () => window.clearInterval(timer);
  }, [state.mode, state.over, state.paused]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
      if (key === "b") {
        event.preventDefault();
        dispatch({ type: "SET_MODE", mode: state.mode === "BOT" ? "KAMU" : "BOT" });
        return;
      }
      const action = KEY_ACTIONS[key];
      if (action) {
        event.preventDefault();
        dispatch(action);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [state.mode]);

  return { state, dispatch };
}
