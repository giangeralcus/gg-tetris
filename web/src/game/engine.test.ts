import { describe, expect, it } from "vitest";
import {
  adaptiveEasyLevel,
  botStep,
  createGame,
  EASY_BASE_SCORE,
  gameReducer,
  ghostPiece,
  hardDrop,
  holdPiece,
  movePiece,
  rotatePiece,
} from "./engine";
import { COLS, ROWS } from "./pieces";

function blockCount(board: ReturnType<typeof createGame>["board"]): number {
  return board.reduce(
    (total, row) => total + row.filter((cell) => cell !== null).length,
    0,
  );
}

describe("engine gg-tetris", () => {
  it("membuat papan 10 x 20 dan satu 7-bag lengkap", () => {
    const state = createGame(42);
    expect(state.board).toHaveLength(ROWS);
    expect(state.board.every((row) => row.length === COLS)).toBe(true);
    expect(new Set([state.active.kind, ...state.next.slice(0, 6)]).size).toBe(7);
  });

  it("menggerakkan dan memutar piece tanpa menabrak", () => {
    const state = createGame(42);
    const shifted = movePiece(state, -1);
    const rotated = rotatePiece(shifted);
    expect(shifted.active.x).toBe(state.active.x - 1);
    expect(rotated.active.rotation).toBe(1);
  });

  it("hard drop mengunci empat block dan menambah skor", () => {
    const dropped = hardDrop(createGame(42));
    expect(blockCount(dropped.board)).toBe(4);
    expect(dropped.score).toBeGreaterThan(0);
  });

  it("hold hanya dapat dipakai sekali sebelum piece dikunci", () => {
    const state = createGame(42);
    const held = holdPiece(state);
    const heldAgain = holdPiece(held);
    expect(held.hold).toBe(state.active.kind);
    expect(held.canHold).toBe(false);
    expect(heldAgain).toBe(held);
  });

  it("ghost selalu berada di bawah atau sejajar dengan piece aktif", () => {
    const state = createGame(42);
    expect(ghostPiece(state).y).toBeGreaterThanOrEqual(state.active.y);
  });

  it("membersihkan satu baris lewat jalur lock asli", () => {
    const state = createGame(42);
    const board = state.board.map((row) => [...row]);
    board[ROWS - 1] = Array.from({ length: COLS }, (_, x) => (x >= 3 && x <= 6 ? null : "J"));
    const result = hardDrop({
      ...state,
      board,
      active: { kind: "I", rotation: 0, x: 3, y: ROWS - 2 },
    });
    expect(result.lines).toBe(1);
    expect(result.score).toBe(100);
  });

  it("mode BOT memilih posisi dan mengunci piece", () => {
    const result = botStep({ ...createGame(42), mode: "BOT" });
    expect(blockCount(result.board)).toBe(4);
    expect(result.mode).toBe("BOT");
  });

  it("menjaga zona EASY di level 1 sampai 3 hingga batas rekor", () => {
    expect(adaptiveEasyLevel(0, 0)).toBe(1);
    expect(adaptiveEasyLevel(EASY_BASE_SCORE, 0)).toBe(3);
    expect(adaptiveEasyLevel(20_000, 20_000)).toBe(3);
  });

  it("mulai level 4 setelah melewati rekor dan terus naik", () => {
    expect(adaptiveEasyLevel(20_001, 20_000)).toBe(4);
    expect(adaptiveEasyLevel(25_000, 20_000)).toBeGreaterThan(4);
  });

  it("membekukan batas rekor selama satu permainan", () => {
    const state = createGame(42, 10_000);
    const result = hardDrop({ ...state, score: 9_999 });
    expect(result.best).toBeGreaterThan(10_000);
    expect(result.recordTarget).toBe(10_000);
    expect(result.level).toBe(4);
  });

  it("memakai rekor baru sebagai batas EASY pada game berikutnya", () => {
    const state = { ...createGame(42, 10_000), best: 15_000 };
    const reset = gameReducer(state, { type: "RESET", seed: 43 });
    expect(reset.recordTarget).toBe(15_000);
    expect(adaptiveEasyLevel(reset.recordTarget, reset.recordTarget)).toBe(3);
    expect(adaptiveEasyLevel(reset.recordTarget + 1, reset.recordTarget)).toBe(4);
  });
});
