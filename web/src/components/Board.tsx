import { memo, useMemo, type CSSProperties } from "react";
import { cellsOf, ghostPiece, type GameState } from "../game/engine";
import { COLS, PIECE_COLORS, ROWS, type PieceKind } from "../game/pieces";

interface CellView {
  kind: PieceKind | null;
  state: "empty" | "locked" | "active" | "ghost";
}

const Cell = memo(function Cell({ kind, state }: CellView) {
  const style = kind
    ? ({ "--piece-color": PIECE_COLORS[kind] } as CSSProperties)
    : undefined;
  return <span className={`board-cell board-cell--${state}`} style={style} />;
});

export const Board = memo(function Board({ state }: { state: GameState }) {
  const cells = useMemo(() => {
    const active = new Map(cellsOf(state.active).map(([x, y]) => [`${x}:${y}`, state.active.kind]));
    const ghost = new Map(cellsOf(ghostPiece(state)).map(([x, y]) => [`${x}:${y}`, state.active.kind]));
    const result: CellView[] = [];
    for (let y = 0; y < ROWS; y += 1) {
      for (let x = 0; x < COLS; x += 1) {
        const key = `${x}:${y}`;
        const activeKind = active.get(key);
        if (activeKind) {
          result.push({ kind: activeKind, state: "active" });
        } else if (state.board[y][x]) {
          result.push({ kind: state.board[y][x], state: "locked" });
        } else if (ghost.has(key)) {
          result.push({ kind: state.active.kind, state: "ghost" });
        } else {
          result.push({ kind: null, state: "empty" });
        }
      }
    }
    return result;
  }, [state.active, state.board]);

  return (
    <div className="board-wrap">
      <div className="board" role="grid" aria-label="Papan gg-tetris">
        {cells.map((cell, index) => <Cell key={index} {...cell} />)}
      </div>
      {state.paused ? <div className="board-message">DIJEDA</div> : null}
      {state.over ? (
        <div className="board-message board-message--over">
          <strong>GAME SELESAI</strong>
          <span>Tekan Main lagi</span>
        </div>
      ) : null}
    </div>
  );
});
