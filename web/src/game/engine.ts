import { COLS, PIECE_KINDS, ROTATIONS, ROWS, type CellPoint, type PieceKind } from "./pieces";

export type Board = (PieceKind | null)[][];
export type GameMode = "KAMU" | "BOT";

export interface ActivePiece {
  kind: PieceKind;
  rotation: number;
  x: number;
  y: number;
}

export interface GameState {
  board: Board;
  active: ActivePiece;
  next: PieceKind[];
  hold: PieceKind | null;
  canHold: boolean;
  score: number;
  lines: number;
  level: number;
  best: number;
  recordTarget: number;
  mode: GameMode;
  paused: boolean;
  over: boolean;
  randomSeed: number;
}

export type GameAction =
  | { type: "MOVE"; dx: -1 | 1 }
  | { type: "SOFT_DROP" }
  | { type: "HARD_DROP" }
  | { type: "ROTATE" }
  | { type: "HOLD" }
  | { type: "TICK" }
  | { type: "BOT_STEP" }
  | { type: "SET_MODE"; mode: GameMode }
  | { type: "TOGGLE_PAUSE" }
  | { type: "RESET"; seed?: number };

const SCORE_TABLE = [0, 100, 300, 500, 800] as const;
export const EASY_BASE_SCORE = 5_000;

export function adaptiveEasyLevel(score: number, recordScore: number): number {
  const safeScore = Math.max(0, Math.trunc(score));
  const target = Math.max(EASY_BASE_SCORE, Math.trunc(recordScore));
  if (safeScore <= target) {
    return Math.min(3, 1 + Math.floor((safeScore / target) * 3));
  }
  const step = Math.max(1_000, Math.min(5_000, Math.floor(target / 5)));
  return Math.min(20, 4 + Math.floor((safeScore - target) / step));
}

export function emptyBoard(): Board {
  return Array.from({ length: ROWS }, () => Array<PieceKind | null>(COLS).fill(null));
}

function normalizeSeed(seed: number): number {
  const normalized = Math.abs(Math.trunc(seed)) % 2_147_483_647;
  return normalized || 1;
}

function randomStep(seed: number): readonly [value: number, seed: number] {
  const nextSeed = (seed * 48_271) % 2_147_483_647;
  return [nextSeed / 2_147_483_647, nextSeed];
}

function shuffledBag(seed: number): readonly [bag: PieceKind[], seed: number] {
  const bag = [...PIECE_KINDS];
  let nextSeed = seed;
  for (let index = bag.length - 1; index > 0; index -= 1) {
    const [value, steppedSeed] = randomStep(nextSeed);
    nextSeed = steppedSeed;
    const swapIndex = Math.floor(value * (index + 1));
    [bag[index], bag[swapIndex]] = [bag[swapIndex], bag[index]];
  }
  return [bag, nextSeed];
}

function fillNext(next: PieceKind[], seed: number): readonly [next: PieceKind[], seed: number] {
  const filled = [...next];
  let nextSeed = seed;
  while (filled.length < 6) {
    const [bag, steppedSeed] = shuffledBag(nextSeed);
    filled.push(...bag);
    nextSeed = steppedSeed;
  }
  return [filled, nextSeed];
}

function spawn(kind: PieceKind): ActivePiece {
  return { kind, rotation: 0, x: 3, y: 0 };
}

function takeNext(next: PieceKind[], seed: number): readonly [ActivePiece, PieceKind[], number] {
  const [filled, nextSeed] = fillNext(next, seed);
  const [kind, ...rest] = filled;
  return [spawn(kind), rest, nextSeed];
}

export function createGame(seed = Date.now(), best = 0): GameState {
  const randomSeed = normalizeSeed(seed);
  const [active, next, nextSeed] = takeNext([], randomSeed);
  return {
    board: emptyBoard(),
    active,
    next,
    hold: null,
    canHold: true,
    score: 0,
    lines: 0,
    level: 1,
    best,
    recordTarget: Math.max(EASY_BASE_SCORE, best),
    mode: "KAMU",
    paused: false,
    over: false,
    randomSeed: nextSeed,
  };
}

export function cellsOf(piece: ActivePiece): CellPoint[] {
  return ROTATIONS[piece.kind][piece.rotation].map(
    ([x, y]) => [piece.x + x, piece.y + y] as const,
  );
}

export function collides(board: Board, piece: ActivePiece): boolean {
  return cellsOf(piece).some(([x, y]) => (
    x < 0 || x >= COLS || y >= ROWS || (y >= 0 && board[y][x] !== null)
  ));
}

function moved(piece: ActivePiece, dx: number, dy: number): ActivePiece {
  return { ...piece, x: piece.x + dx, y: piece.y + dy };
}

function clearLines(board: Board): readonly [Board, number] {
  const remaining = board.filter((row) => row.some((cell) => cell === null));
  const cleared = ROWS - remaining.length;
  const cleanRows = Array.from({ length: cleared }, () => Array<PieceKind | null>(COLS).fill(null));
  return [[...cleanRows, ...remaining], cleared];
}

function merge(board: Board, piece: ActivePiece): Board {
  const merged = board.map((row) => [...row]);
  for (const [x, y] of cellsOf(piece)) {
    if (y >= 0 && y < ROWS && x >= 0 && x < COLS) merged[y][x] = piece.kind;
  }
  return merged;
}

function withBest(state: GameState): GameState {
  return {
    ...state,
    best: Math.max(state.best, state.score),
    level: adaptiveEasyLevel(state.score, state.recordTarget),
  };
}

function lock(state: GameState): GameState {
  const [board, cleared] = clearLines(merge(state.board, state.active));
  const lines = state.lines + cleared;
  const score = state.score + SCORE_TABLE[cleared] * state.level;
  const [active, next, randomSeed] = takeNext(state.next, state.randomSeed);
  const nextState: GameState = {
    ...state,
    board,
    active,
    next,
    randomSeed,
    score,
    lines,
    canHold: true,
  };
  return withBest({ ...nextState, over: collides(board, active) });
}

export function movePiece(state: GameState, dx: -1 | 1): GameState {
  if (state.paused || state.over) return state;
  const active = moved(state.active, dx, 0);
  return collides(state.board, active) ? state : { ...state, active, mode: "KAMU" };
}

export function rotatePiece(state: GameState): GameState {
  if (state.paused || state.over) return state;
  const rotation = (state.active.rotation + 1) % 4;
  for (const offset of [0, -1, 1, -2, 2]) {
    const active = { ...state.active, rotation, x: state.active.x + offset };
    if (!collides(state.board, active)) return { ...state, active, mode: "KAMU" };
  }
  return state;
}

export function softDrop(state: GameState): GameState {
  if (state.paused || state.over) return state;
  const active = moved(state.active, 0, 1);
  if (collides(state.board, active)) return lock({ ...state, mode: "KAMU" });
  return withBest({ ...state, active, score: state.score + 1, mode: "KAMU" });
}

export function hardDrop(state: GameState): GameState {
  if (state.paused || state.over) return state;
  let active = state.active;
  let distance = 0;
  while (!collides(state.board, moved(active, 0, 1))) {
    active = moved(active, 0, 1);
    distance += 1;
  }
  return lock(withBest({ ...state, active, score: state.score + distance * 2 }));
}

export function holdPiece(state: GameState): GameState {
  if (state.paused || state.over || !state.canHold) return state;
  if (state.hold === null) {
    const [active, next, randomSeed] = takeNext(state.next, state.randomSeed);
    return { ...state, active, next, randomSeed, hold: state.active.kind, canHold: false, mode: "KAMU" };
  }
  return {
    ...state,
    active: spawn(state.hold),
    hold: state.active.kind,
    canHold: false,
    mode: "KAMU",
  };
}

export function tick(state: GameState): GameState {
  if (state.paused || state.over || state.mode === "BOT") return state;
  const active = moved(state.active, 0, 1);
  return collides(state.board, active) ? lock(state) : { ...state, active };
}

export function ghostPiece(state: GameState): ActivePiece {
  let ghost = state.active;
  while (!collides(state.board, moved(ghost, 0, 1))) ghost = moved(ghost, 0, 1);
  return ghost;
}

function evaluate(board: Board, cleared: number): number {
  const heights: number[] = [];
  let holes = 0;
  for (let x = 0; x < COLS; x += 1) {
    let first = ROWS;
    for (let y = 0; y < ROWS; y += 1) {
      if (board[y][x] !== null) {
        if (first === ROWS) first = y;
      } else if (first !== ROWS) {
        holes += 1;
      }
    }
    heights.push(ROWS - first);
  }
  let bumpiness = 0;
  for (let index = 0; index < heights.length - 1; index += 1) {
    bumpiness += Math.abs(heights[index] - heights[index + 1]);
  }
  const aggregateHeight = heights.reduce((total, height) => total + height, 0);
  return -0.510066 * aggregateHeight + 0.760666 * cleared - 0.35663 * holes - 0.184483 * bumpiness;
}

function bestBotPiece(state: GameState): ActivePiece | null {
  let best: { score: number; piece: ActivePiece } | null = null;
  for (let rotation = 0; rotation < 4; rotation += 1) {
    for (let x = -3; x < COLS + 3; x += 1) {
      let piece: ActivePiece = { ...state.active, rotation, x, y: 0 };
      if (collides(state.board, piece)) continue;
      while (!collides(state.board, moved(piece, 0, 1))) piece = moved(piece, 0, 1);
      const [board, cleared] = clearLines(merge(state.board, piece));
      const score = evaluate(board, cleared);
      if (best === null || score > best.score) best = { score, piece };
    }
  }
  return best?.piece ?? null;
}

export function botStep(state: GameState): GameState {
  if (state.paused || state.over || state.mode !== "BOT") return state;
  const active = bestBotPiece(state);
  return active === null ? lock(state) : hardDrop({ ...state, active, mode: "BOT" });
}

export function gameReducer(state: GameState, action: GameAction): GameState {
  switch (action.type) {
    case "MOVE": return movePiece(state, action.dx);
    case "SOFT_DROP": return softDrop(state);
    case "HARD_DROP": return hardDrop({ ...state, mode: "KAMU" });
    case "ROTATE": return rotatePiece(state);
    case "HOLD": return holdPiece(state);
    case "TICK": return tick(state);
    case "BOT_STEP": return botStep(state);
    case "SET_MODE": return { ...state, mode: action.mode, paused: false };
    case "TOGGLE_PAUSE": return state.over ? state : { ...state, paused: !state.paused };
    case "RESET": return createGame(action.seed ?? Date.now(), state.best);
  }
}
