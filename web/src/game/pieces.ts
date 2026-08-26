export const COLS = 10;
export const ROWS = 20;

export type PieceKind = "I" | "O" | "T" | "S" | "Z" | "J" | "L";
export type CellPoint = readonly [x: number, y: number];

export const PIECE_KINDS: readonly PieceKind[] = ["I", "O", "T", "S", "Z", "J", "L"];

export const PIECE_COLORS: Record<PieceKind, string> = {
  I: "#00dfff",
  O: "#ffd500",
  T: "#a943ff",
  S: "#25e56c",
  Z: "#ff335f",
  J: "#3478ff",
  L: "#ff941f",
};

const BASE: Record<PieceKind, readonly CellPoint[]> = {
  I: [[0, 1], [1, 1], [2, 1], [3, 1]],
  O: [[1, 0], [2, 0], [1, 1], [2, 1]],
  T: [[1, 0], [0, 1], [1, 1], [2, 1]],
  S: [[1, 0], [2, 0], [0, 1], [1, 1]],
  Z: [[0, 0], [1, 0], [1, 1], [2, 1]],
  J: [[0, 0], [0, 1], [1, 1], [2, 1]],
  L: [[2, 0], [0, 1], [1, 1], [2, 1]],
};

function rotate(cells: readonly CellPoint[], size: number): CellPoint[] {
  return cells.map(([x, y]) => [size - 1 - y, x] as const);
}

function makeRotations(kind: PieceKind): readonly (readonly CellPoint[])[] {
  if (kind === "O") return [BASE.O, BASE.O, BASE.O, BASE.O];
  const size = kind === "I" ? 4 : 3;
  const rotations: CellPoint[][] = [BASE[kind].map(([x, y]) => [x, y])];
  for (let index = 1; index < 4; index += 1) {
    rotations.push(rotate(rotations[index - 1], size));
  }
  return rotations;
}

export const ROTATIONS: Record<PieceKind, readonly (readonly CellPoint[])[]> = {
  I: makeRotations("I"),
  O: makeRotations("O"),
  T: makeRotations("T"),
  S: makeRotations("S"),
  Z: makeRotations("Z"),
  J: makeRotations("J"),
  L: makeRotations("L"),
};
