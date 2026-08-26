import type { CSSProperties } from "react";
import { PIECE_COLORS, ROTATIONS, type PieceKind } from "../game/pieces";

export function MiniPiece({ kind }: { kind: PieceKind | null }) {
  const occupied = new Set(kind ? ROTATIONS[kind][0].map(([x, y]) => `${x}:${y}`) : []);
  return (
    <div className="mini-piece" aria-label={kind ? `Block ${kind}` : "Kosong"}>
      {Array.from({ length: 16 }, (_, index) => {
        const x = index % 4;
        const y = Math.floor(index / 4);
        const filled = kind !== null && occupied.has(`${x}:${y}`);
        const style = filled
          ? ({ "--piece-color": PIECE_COLORS[kind] } as CSSProperties)
          : undefined;
        return <span key={index} className={filled ? "mini-cell mini-cell--filled" : "mini-cell"} style={style} />;
      })}
    </div>
  );
}
