import type { GameState } from "../game/engine";
import { MiniPiece } from "./MiniPiece";

function Stat({ label, value, tone }: { label: string; value: string; tone: string }) {
  return (
    <div className="stat">
      <span>{label}</span>
      <strong style={{ color: tone }}>{value}</strong>
    </div>
  );
}

export function MobileStats({ state }: { state: GameState }) {
  return (
    <div className="mobile-stats" aria-label="Statistik game">
      <Stat label="SKOR" value={state.score.toLocaleString("id-ID")} tone="#149bff" />
      <Stat label="BARIS" value={String(state.lines)} tone="#a943ff" />
      <Stat label="LEVEL" value={String(state.level)} tone="#ff3ca6" />
      <Stat label="BATAS" value={state.recordTarget.toLocaleString("id-ID")} tone="#25e56c" />
    </div>
  );
}

export function StatsRail({ state }: { state: GameState }) {
  return (
    <aside className="stats-rail" aria-label="Detail game">
      <Stat label="PEMAIN" value="PLAYER" tone="#00c8ff" />
      <Stat label="SKOR" value={state.score.toLocaleString("id-ID")} tone="#149bff" />
      <Stat label="BARIS" value={String(state.lines)} tone="#a943ff" />
      <Stat label="LEVEL" value={String(state.level)} tone="#ff3ca6" />
      <Stat label="TERBAIK" value={state.best.toLocaleString("id-ID")} tone="#ffd500" />
      <Stat label="BATAS" value={state.recordTarget.toLocaleString("id-ID")} tone="#25e56c" />
      <Stat label="MODE" value={state.mode} tone="#149bff" />
    </aside>
  );
}

export function PieceRail({ state }: { state: GameState }) {
  return (
    <aside className="piece-rail" aria-label="Block berikutnya dan simpanan">
      <section>
        <h2>BERIKUTNYA</h2>
        {state.next.slice(0, 3).map((kind, index) => <MiniPiece key={`${kind}-${index}`} kind={kind} />)}
      </section>
      <section className="hold-piece">
        <h2>SIMPAN</h2>
        <MiniPiece kind={state.hold} />
      </section>
    </aside>
  );
}
