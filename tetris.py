#!/usr/bin/env python3
"""gg-tetris - Terminal Tetris with two modes: YOU play, or the bot plays.

Standard library only. Windows-first (enables ANSI truecolor, reads keys
via msvcrt) with a POSIX fallback.

Usage:
    python tetris.py                    # interactive main menu
    python tetris.py --bot              # launch straight in BOT mode (MEDIUM)
    python tetris.py --difficulty HARD  # launch straight on EASY/MEDIUM/HARD
    python tetris.py --seed 42          # deterministic piece sequence
    python tetris.py --player GIAN      # set and persist active player
    python tetris.py --selftest         # logic tests + bot benchmark, then exit

Switching modes mid-game:
    B                  toggle between YOU <-> BOT at any moment
    <any move key>     while the bot plays, instantly takes over (switches
                       to manual and applies your move)

Keys (in game):
    Left/Right or A/D   move         Up/W   rotate CW
    Down/S              soft drop    Space  hard drop
    C                   hold         P      pause
    R                   restart      Q      back to menu
    Ctrl+C              quit

Author: Gian Geralcus
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
from pathlib import Path

AUTHOR = "Gian Geralcus"

GITHUB_URL = "https://github.com/giangeralcus/gg-tetris"
HS_FILE = Path(__file__).with_name("highscores.json")
PL_FILE = Path(__file__).with_name("players.json")
MAX_NAME_LEN = 12


def load_scores(path: Path | None = None) -> list[dict]:
    """Read the persisted high-score list (top 10, best first)."""
    p = path or HS_FILE
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            return []
        return [e for e in data
                if isinstance(e, dict) and isinstance(e.get("score", 0), (int, float))]
    except (OSError, ValueError):
        return []


def _center_visible(content: str, width: int) -> str:
    """Center ANSI-coded content based on visible length."""
    pad = max(0, (width - _visible_len(content)) // 2)
    return " " * pad + content


def save_score(entry: dict, path: Path | None = None) -> list[dict]:
    """Append an entry, keep top 10 by score, persist atomically."""
    p = path or HS_FILE
    scores = load_scores(p)
    scores.append(entry)
    scores.sort(key=lambda e: e.get("score", 0), reverse=True)
    scores = scores[:10]
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(scores, indent=1), encoding="utf-8")
    os.replace(tmp, p)
    return scores


def sanitize_player_name(raw: str, max_len: int = MAX_NAME_LEN) -> str:
    """Normalize a player name: uppercase, whitelist chars, cap length."""
    cleaned = re.sub(r"[^A-Za-z0-9 \-_.]", "", str(raw)).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)[:max_len].strip()
    return (cleaned or "PLAYER").upper()


def load_players(path: Path | None = None) -> dict:
    """Read persisted players: {"current": str, "players": [str]}."""
    p = path or PL_FILE
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"current": "", "players": []}
        current = data.get("current")
        players = data.get("players")
        if not isinstance(players, list):
            players = []
        return {
            "current": (
                sanitize_player_name(current)
                if isinstance(current, str) and current.strip()
                else ""
            ),
            "players": [n for n in players if isinstance(n, str)],
        }
    except (OSError, ValueError):
        return {"current": "", "players": []}


def save_current_player(name: str, path: Path | None = None) -> dict:
    """Set the active player (sanitized), keep recency list, persist atomically."""
    p = path or PL_FILE
    name = sanitize_player_name(name)
    prev = load_players(p)
    players = [n for n in prev["players"] if n != name]
    players.insert(0, name)
    data = {"current": name, "players": players[:20]}
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, p)
    return data


def resolve_initial_player(cli_player: str = "", path: Path | None = None) -> str:
    """Save --player if provided; otherwise load persisted current player ('' if unset)."""
    if cli_player.strip():
        return save_current_player(cli_player, path)["current"]
    return load_players(path)["current"]

# ---------------------------------------------------------------------------
# Constants and piece definitions
# ---------------------------------------------------------------------------

VISIBLE_ROWS = 20
HIDDEN_ROWS = 2
TOTAL_ROWS = VISIBLE_ROWS + HIDDEN_ROWS
COLS = 10
LOCK_DELAY = 0.5          # seconds a grounded piece may slide before locking
MAX_LOCK_RESETS = 15      # lock-delay resets per piece (anti-stall cap)
PIECES_PER_LEVEL = 10     # level up every 10 cleared lines
EASY_BASE_SCORE = 5_000   # first-run comfort zone before adaptive ramp

_BASE_SHAPES = {
    "I": ("....",
          "XXXX",
          "....",
          "...."),
    "O": ("XX",
          "XX"),
    "T": (".X.",
          "XXX",
          "..."),
    "S": (".XX",
          "XX.",
          "..."),
    "Z": ("XX.",
          ".XX",
          "..."),
    "J": ("X..",
          "XXX",
          "..."),
    "L": ("..X",
          "XXX",
          "..."),
}


def _rot_cw(matrix: tuple[str, ...]) -> tuple[str, ...]:
    """Rotate a character matrix 90 degrees clockwise."""
    h, w = len(matrix), len(matrix[0])
    return tuple("".join(matrix[h - 1 - x][y] for x in range(h)) for y in range(w))


def _cells_of(matrix: tuple[str, ...]) -> tuple[tuple[int, int], ...]:
    return tuple((x, y) for y, row in enumerate(matrix) for x, c in enumerate(row) if c == "X")


# ROTATIONS[kind][rot] -> ((x, y), ...) cells, rot 0=spawn, 1=CW, 2=180, 3=CCW
ROTATIONS: dict[str, list[tuple[tuple[int, int], ...]]] = {}
WIDTHS: dict[str, int] = {}
for _kind, _mat in _BASE_SHAPES.items():
    _rots = [_mat]
    for _ in range(3):
        _rots.append(_rot_cw(_rots[-1]))
    ROTATIONS[_kind] = [_cells_of(m) for m in _rots]
    WIDTHS[_kind] = len(_mat[0])

# SRS wall-kick offsets in SRS convention (y positive = UP); applied with dy
# negated because our grid grows downward. Keyed by (from_rot, to_rot).
_KICKS_JLSTZ = {
    (0, 1): ((0, 0), (-1, 0), (-1, 1), (0, -2), (-1, -2)),
    (1, 0): ((0, 0), (1, 0), (1, -1), (0, 2), (1, 2)),
    (1, 2): ((0, 0), (1, 0), (1, -1), (0, 2), (1, 2)),
    (2, 1): ((0, 0), (-1, 0), (-1, 1), (0, -2), (-1, -2)),
    (2, 3): ((0, 0), (1, 0), (1, 1), (0, -2), (1, -2)),
    (3, 2): ((0, 0), (-1, 0), (-1, -1), (0, 2), (-1, 2)),
    (3, 0): ((0, 0), (-1, 0), (-1, -1), (0, 2), (-1, 2)),
    (0, 3): ((0, 0), (1, 0), (1, 1), (0, -2), (1, -2)),
}
_KICKS_I = {
    (0, 1): ((0, 0), (-2, 0), (1, 0), (-2, -1), (1, 2)),
    (1, 0): ((0, 0), (2, 0), (-1, 0), (2, 1), (-1, -2)),
    (1, 2): ((0, 0), (-1, 0), (2, 0), (-1, 2), (2, -1)),
    (2, 1): ((0, 0), (1, 0), (-2, 0), (1, -2), (-2, 1)),
    (2, 3): ((0, 0), (2, 0), (-1, 0), (2, 1), (-1, -2)),
    (3, 2): ((0, 0), (-2, 0), (1, 0), (-2, -1), (1, 2)),
    (3, 0): ((0, 0), (1, 0), (-2, 0), (1, -2), (-2, 1)),
    (0, 3): ((0, 0), (-1, 0), (2, 0), (-1, 2), (2, -1)),
}
_KICKS_O = {(a, b): ((0, 0),) for a in range(4) for b in range(4)}

LINE_SCORES = {1: 100, 2: 300, 3: 500, 4: 800}
CLEAR_NAMES = {1: "SINGLE", 2: "DOUBLE", 3: "TRIPLE", 4: "TETRIS!"}

DIFFICULTIES = {
    "EASY": {"start_level": 1},
    "MEDIUM": {"start_level": 4},
    "HARD": {"start_level": 8},
}

MAIN_MENU = [
    ("PLAY", "kamu yang main", "00E5FF"),
    ("PLAYER", "atur nama pemain", "2E7CF6"),
    ("WATCH BOT", "tonton AI main sendiri", "C838F1"),
    ("ABOUT", "tentang gg-tetris", "FFD500"),
    ("QUIT", "keluar dari game", "8A93A6"),
]
DIFF_MENU = [
    ("EASY", "start level 1 - santai", "26E56C"),
    ("MEDIUM", "start level 4 - standar", "FFD500"),
    ("HARD", "start level 8 - cepat", "FF3355"),
    ("BACK", "kembali ke menu utama", "8A93A6"),
]

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _visible_len(s: str) -> int:
    return len(_ANSI_RE.sub("", s))


def menu_move(sel: int, action: str, n: int) -> int:
    """Cursor movement for menus with wrap-around."""
    if action == "up":
        return (sel - 1) % n
    if action == "down":
        return (sel + 1) % n
    return sel


def rainbow_bar(width: int) -> str:
    stops = [(0, 229, 255), (200, 56, 241), (255, 154, 31)]
    seg = width / (len(stops) - 1)
    parts = []
    for i in range(width):
        t = i / seg
        k = min(int(t), len(stops) - 2)
        f = t - k
        rgb = tuple(round(a + (b - a) * f) for a, b in zip(stops[k], stops[k + 1]))
        parts.append(f"\x1b[48;2;{rgb[0]};{rgb[1]};{rgb[2]}m ")
    return "".join(parts) + C_RESET


def _box_row(W: int, content: str) -> str:
    pad = W - 2 - _visible_len(content)
    return f"{C_BORDER}|{C_RESET} {content}{' ' * max(0, pad)} {C_BORDER}|{C_RESET}"


def render_menu(page: str, sel: int, player: str = "") -> str:
    W = 46
    items = MAIN_MENU if page == "main" else DIFF_MENU
    title = "MAIN MENU" if page == "main" else "PILIH DIFFICULTY"
    out = ["\x1b[H"]
    out.append(f"{C_BORDER}{'╔' + '═' * W + '╗'}{C_RESET}\x1b[K")
    out.append(_box_row(W, ""))
    logo = _gradient("g g - T E T R I S", (0, 229, 255), (200, 56, 241))
    out.append(_box_row(W, _center_visible(logo, W - 2)))
    out.append(_box_row(W, _center_visible(rainbow_bar(34), W - 2)))
    deco = " ".join(paint_cell(k, "locked") for k in ("I", "O", "T", "S", "Z", "J", "L"))
    out.append(_box_row(W, _center_visible(deco, W - 2)))
    out.append(_box_row(W, ""))
    out.append(_box_row(W, _center_visible(f"{C_LABEL}{title}{C_RESET}", W - 2)))
    out.append(_box_row(W, ""))
    for idx, (label, desc, hexcolor) in enumerate(items):
        r, g_, b = _rgb(hexcolor)
        if label == "PLAYER":
            desc = f"sekarang: {player or '-'}"
        cursor = "\u25b8 " if idx == sel else "  "
        if idx == sel:
            style = f"\x1b[1;38;2;17;20;26;48;2;{r};{g_};{b}m"
            line = f"{cursor}{label:<10}{desc}"
        else:
            style = f"\x1b[38;2;{r};{g_};{b}m"
            line = f"{cursor}{style}{label:<10}{C_DIMTXT}{desc}"
        out.append(_box_row(W, style + line + C_RESET))
    out.append(_box_row(W, ""))
    hint1 = "\u2191\u2193/WS pilih \u00b7 Enter OK \u00b7 1-9 cepat"
    hint2 = "Esc kembali/keluar"
    out.append(_box_row(W, _center_visible(f"{C_DIMTXT}{hint1}{C_RESET}", W - 2)))
    out.append(_box_row(W, _center_visible(f"{C_DIMTXT}{hint2}{C_RESET}", W - 2)))
    out.append(f"{C_BORDER}{'╚' + '═' * W + '╝'}{C_RESET}\x1b[K")
    out.append("\x1b[K")
    out.append(f"{C_DIMTXT}gg-tetris v2 by {AUTHOR} \u00b7 {GITHUB_URL}{C_RESET}\x1b[K")
    return "\n".join(out)


def render_about() -> str:
    W = 46
    out = ["\x1b[H"]
    out.append(f"{C_BORDER}{'╔' + '═' * W + '╗'}{C_RESET}\x1b[K")
    out.append(_box_row(W, ""))
    out.append(_box_row(W, _center_visible(_gradient("ABOUT GG-TETRIS", (0, 229, 255), (255, 154, 31)), W - 2)))
    out.append(_box_row(W, ""))
    lines = [
        (f"{C_VALUE}Terminal Tetris dengan dua mode.{C_RESET}", ""),
        ("", ""),
        (f"{C_LABEL}Author{C_RESET}   {C_VALUE}{AUTHOR}{C_RESET}", ""),
        (f"{C_LABEL}GitHub{C_RESET}   {C_LABEL}{GITHUB_URL}{C_RESET}", ""),
        (f"{C_LABEL}Version{C_RESET} {C_VALUE}2.0{C_RESET}", ""),
        ("", ""),
        (f"{paint_cell('T', 'ghost')} {C_DIMTXT}= posisi jatuh (ghost piece)", ""),
        (f"{C_LABEL}Mode{C_RESET}     YOU main manual, BOT main AI", ""),
        (f"{C_LABEL}Difficulty{C_RESET} EASY / MEDIUM / HARD", ""),
        (f"{C_LABEL}Highscore{C_RESET} top 10 + nama pemain (players.json)", ""),
        ("", ""),
        (f"{C_DIMTXT}Tekan tombol apa pun untuk kembali{C_RESET}", ""),
    ]
    for content, _ in lines:
        out.append(_box_row(W, content))
    out.append(f"{C_BORDER}{'╚' + '═' * W + '╝'}{C_RESET}\x1b[K")
    return "\n".join(out)


def render_name_entry(buf: str) -> str:
    """Name-entry screen for choosing the active player."""
    W = 46
    out = ["\x1b[H"]
    out.append(f"{C_BORDER}{'╔' + '═' * W + '╗'}{C_RESET}\x1b[K")
    out.append(_box_row(W, ""))
    out.append(_box_row(W, _center_visible(_gradient("NAMA PEMAIN", (0, 229, 255), (200, 56, 241)), W - 2)))
    out.append(_box_row(W, ""))
    shown = f"\u25b8 {buf}_"
    out.append(_box_row(W, _center_visible(f"{C_VALUE}{shown}{C_RESET}", W - 2)))
    out.append(_box_row(W, ""))
    out.append(_box_row(W, _center_visible(f"{C_DIMTXT}A-Z 0-9 spasi - _ . (maks {MAX_NAME_LEN}){C_RESET}", W - 2)))
    out.append(_box_row(W, _center_visible(f"{C_DIMTXT}Enter simpan \u00b7 Backspace hapus \u00b7 Esc batal{C_RESET}", W - 2)))
    out.append(f"{C_BORDER}{'╚' + '═' * W + '╝'}{C_RESET}\x1b[K")
    return "\n".join(out)


def fall_interval(level: int) -> float:
    """Guideline gravity curve: seconds per row at the given level."""
    n = max(1, min(level, 20))
    return max(0.02, (0.8 - (n - 1) * 0.007) ** (n - 1))


def adaptive_easy_level(score: int, record_score: int) -> int:
    """Keep EASY gentle through the old record, then ramp above it."""
    safe_score = max(0, int(score))
    target = max(EASY_BASE_SCORE, int(record_score))
    if safe_score <= target:
        return min(3, 1 + int((safe_score / target) * 3))
    step = max(1_000, min(5_000, target // 5))
    return min(20, 4 + (safe_score - target) // step)


# ---------------------------------------------------------------------------
# Color system (ANSI truecolor)
# ---------------------------------------------------------------------------

def _rgb(hexstr: str) -> tuple[int, int, int]:
    return int(hexstr[0:2], 16), int(hexstr[2:4], 16), int(hexstr[4:6], 16)


def _sgr(rgb: tuple[int, int, int], scale: float = 1.0, bold: bool = False) -> str:
    r, g, b = (max(0, min(255, round(c * scale))) for c in rgb)
    prefix = "\x1b[1;" if bold else "\x1b[0;"
    return f"{prefix}38;2;{r};{g};{b}m"


def _scale_rgb(rgb: tuple[int, int, int], scale: float) -> tuple[int, int, int]:
    return tuple(max(0, min(255, round(c * scale))) for c in rgb)


def _mix_rgb(rgb: tuple[int, int, int], target: tuple[int, int, int],
             amount: float) -> tuple[int, int, int]:
    amount = max(0.0, min(1.0, amount))
    return tuple(round(c + (t - c) * amount) for c, t in zip(rgb, target))


def _outlined_cell(fill: tuple[int, int, int], outline: tuple[int, int, int],
                   bold: bool = False) -> str:
    """Render one 2-column cell with a solid fill and visible side outline."""
    weight = 1 if bold else 0
    return (
        f"\x1b[{weight};38;2;{outline[0]};{outline[1]};{outline[2]};"
        f"48;2;{fill[0]};{fill[1]};{fill[2]}m\u258c\u2590\x1b[0m"
    )


_KIND_HEX = {
    "I": "00E5FF",  # cyan
    "O": "FFD500",  # yellow
    "T": "C838F1",  # purple
    "S": "26E56C",  # green
    "Z": "FF3355",  # red
    "J": "2E7CF6",  # blue
    "L": "FF9A1F",  # orange
}

# Precomputed cell renders per kind. Filled cells use a contrasting side
# outline so neighboring blocks remain easy to distinguish in a solid stack.
_STYLE: dict[str, dict[str, str]] = {}
for _k, _hexv in _KIND_HEX.items():
    _rgbv = _rgb(_hexv)
    _STYLE[_k] = {
        "active": _outlined_cell(_rgbv, _mix_rgb(_rgbv, (255, 255, 255), 0.58), bold=True),
        "locked": _outlined_cell(_scale_rgb(_rgbv, 0.72), _scale_rgb(_rgbv, 0.32)),
        "ghost": _sgr(_rgbv, 0.52) + "\u258f\u2595\x1b[0m",
    }

C_BORDER = _sgr((72, 82, 100))
C_LABEL = _sgr((136, 192, 208))
C_VALUE = "\x1b[1;38;2;236;239;244m"
C_GOLD = "\x1b[1;38;2;255;224;102m"
C_RED = "\x1b[1;38;2;255;69;58m"
C_DIMTXT = "\x1b[38;2;110;118;133m"
C_RESET = "\x1b[0m"


def _gradient(text: str, start: tuple[int, int, int], end: tuple[int, int, int]) -> str:
    n = max(1, len(text) - 1)
    out = []
    for i, ch in enumerate(text):
        t = i / n
        rgb = tuple(round(s + (e - s) * t) for s, e in zip(start, end))
        out.append(f"\x1b[1;38;2;{rgb[0]};{rgb[1]};{rgb[2]}m{ch}")
    return "".join(out) + C_RESET


TITLE_GRADIENT = _gradient("gg-TETRIS", (0, 229, 255), (200, 56, 241))


# ---------------------------------------------------------------------------
# Pure board logic (shared by game, renderer, and bot)
# ---------------------------------------------------------------------------

Grid = list[list[str | None]]


def new_grid() -> Grid:
    return [[None] * COLS for _ in range(TOTAL_ROWS)]


def collides(grid: Grid, kind: str, rot: int, px: int, py: int) -> bool:
    for cx, cy in ROTATIONS[kind][rot]:
        x, y = px + cx, py + cy
        if x < 0 or x >= COLS or y >= TOTAL_ROWS:
            return True
        if y >= 0 and grid[y][x] is not None:
            return True
    return False


def merged(grid: Grid, kind: str, rot: int, px: int, py: int) -> Grid:
    out = [row[:] for row in grid]
    for cx, cy in ROTATIONS[kind][rot]:
        y, x = py + cy, px + cx
        if 0 <= y < TOTAL_ROWS and 0 <= x < COLS:
            out[y][x] = kind
    return out


def clear_lines(grid: Grid) -> tuple[Grid, int]:
    """Return (new_grid, n) with full rows removed and upper rows shifted down."""
    kept = [row[:] for row in grid if any(c is None for c in row)]
    cleared = TOTAL_ROWS - len(kept)
    while len(kept) < TOTAL_ROWS:
        kept.insert(0, [None] * COLS)
    return kept, cleared


class Bag:
    """7-bag randomizer."""

    def __init__(self, rng: random.Random):
        self.rng = rng
        self.queue: list[str] = []
        self._refill()

    def _refill(self) -> None:
        while len(self.queue) <= 7:
            bag = list(_KIND_HEX)
            self.rng.shuffle(bag)
            self.queue.extend(bag)

    def next_kind(self) -> str:
        self._refill()
        return self.queue.pop(0)


# ---------------------------------------------------------------------------
# Game state machine
# ---------------------------------------------------------------------------


class Piece:
    __slots__ = ("kind", "rot", "x", "y")

    def __init__(self, kind: str):
        self.kind = kind
        self.rot = 0
        self.x = (COLS - WIDTHS[kind]) // 2
        self.y = 0


class Game:
    def __init__(self, seed: int | None = None, bot: bool = False, record_scores: bool = True,
                 difficulty: str = "MEDIUM", player: str = ""):
        self.rng = random.Random(seed)
        self.bag = Bag(self.rng)
        self.bot_on = bot
        self.difficulty = difficulty if difficulty in DIFFICULTIES else "MEDIUM"
        self.player = sanitize_player_name(player)
        self.start_level = DIFFICULTIES[self.difficulty]["start_level"]
        self.record_scores = record_scores
        self.top_scores = load_scores()
        self.best = max((e.get("score", 0) for e in self.top_scores), default=0)
        self.easy_record = max(
            (e.get("score", 0) for e in self.top_scores
             if e.get("name") == self.player
             and e.get("mode") == "YOU"
             and e.get("difficulty") == "EASY"),
            default=0,
        )
        self.recorded = False
        self.reset()

    def reset(self) -> None:
        self.grid = new_grid()
        self.current: Piece | None = None
        self.hold: str | None = None
        self.hold_used = False
        self.score = 0
        self.lines = 0
        self.level = self.start_level
        self.record_target = max(EASY_BASE_SCORE, self.easy_record)
        self.over = False
        self.paused = False
        self.fall_acc = 0.0
        self.lock_timer = 0.0
        self.grounded = False
        self.lock_resets = 0
        self.piece_count = 0
        self.last_clear = ""
        self._plan: tuple[int, int] | None = None
        self._plan_failures = 0
        self._bot_replans = 0
        self.recorded = False
        self.spawn()

    # -- spawning / hold ----------------------------------------------------

    def spawn(self) -> None:
        self.current = Piece(self.bag.next_kind())
        self.hold_used = False
        self.fall_acc = 0.0
        self.lock_timer = 0.0
        self.grounded = False
        self.lock_resets = 0
        self._plan = None
        self._plan_failures = 0
        self._bot_replans = 0
        self.piece_count += 1
        p = self.current
        if collides(self.grid, p.kind, p.rot, p.x, p.y):
            self._set_over()

    def _set_over(self) -> None:
        if self.over:
            return
        self.over = True
        if self.record_scores and not self.recorded:
            self.recorded = True
            entry = self._score_entry()
            self.top_scores = save_score(entry)
            self.best = max(self.best, self.score)
            if entry["difficulty"] == "EASY" and entry["mode"] == "YOU":
                self.easy_record = max(self.easy_record, self.score)

    def _score_entry(self) -> dict:
        """Highscore row for this run (name/mode/difficulty included)."""
        return {
            "score": self.score,
            "lines": self.lines,
            "level": self.level,
            "mode": "BOT" if self.bot_on else "YOU",
            "difficulty": self.difficulty,
            "name": self.player,
            "date": time.strftime("%Y-%m-%d"),
        }

    def do_hold(self) -> None:
        if self.current is None or self.hold_used or self.over:
            return
        k = self.current.kind
        if self.hold is None:
            self.hold = k
            self.spawn()  # draws the next piece from the bag
        else:
            swap = self.hold
            self.hold = k
            self.current = Piece(swap)
            self.fall_acc = 0.0
            self.lock_timer = 0.0
            self.grounded = False
            self.lock_resets = 0
            self._plan = None
            p = self.current
            if collides(self.grid, p.kind, p.rot, p.x, p.y):
                self._set_over()
        self.hold_used = True

    # -- moves (return True when something changed) --------------------------

    def move(self, dx: int) -> bool:
        p = self.current
        if p is None or self.over or self.paused:
            return False
        if collides(self.grid, p.kind, p.rot, p.x + dx, p.y):
            return False
        p.x += dx
        self._ground_reset()
        return True

    def rotate(self, dr: int) -> bool:
        p = self.current
        if p is None or self.over or self.paused:
            return False
        target = (p.rot + dr) % 4
        table = _KICKS_O if p.kind == "O" else _KICKS_I if p.kind == "I" else _KICKS_JLSTZ
        for kx, ky in table[(p.rot, target)]:
            nx, ny = p.x + kx, p.y - ky  # SRS y-up -> grid y-down
            if not collides(self.grid, p.kind, target, nx, ny):
                p.rot, p.x, p.y = target, nx, ny
                self._ground_reset()
                return True
        return False

    def soft_drop(self) -> bool:
        return self._step_down(reward=1)

    def hard_drop(self) -> int:
        p = self.current
        if p is None or self.over or self.paused:
            return 0
        dist = 0
        while not collides(self.grid, p.kind, p.rot, p.x, p.y + 1):
            p.y += 1
            dist += 1
        self.score += dist * 2
        self._update_level()
        self._lock()
        return dist

    def _step_down(self, reward: int) -> bool:
        p = self.current
        if p is None or self.over or self.paused:
            return False
        if collides(self.grid, p.kind, p.rot, p.x, p.y + 1):
            return False
        p.y += 1
        self.score += reward
        if reward:
            self._update_level()
        self.grounded = False
        self.lock_timer = 0.0
        return True

    def _ground_reset(self) -> None:
        """Lock-delay reset after a successful move/rotate."""
        p = self.current
        if p is None:
            return
        if collides(self.grid, p.kind, p.rot, p.x, p.y + 1):
            if self.lock_resets < MAX_LOCK_RESETS:
                self.lock_timer = 0.0
                self.lock_resets += 1
        else:
            self.grounded = False
            self.lock_timer = 0.0

    # -- gravity / locking ---------------------------------------------------

    def _update_level(self) -> None:
        if self.difficulty == "EASY":
            self.level = adaptive_easy_level(self.score, self.record_target)
        else:
            self.level = max(self.start_level, self.lines // PIECES_PER_LEVEL + 1)

    def tick(self, dt: float) -> None:
        if self.over or self.paused or self.current is None or self.bot_on:
            return
        p = self.current
        grounded_now = collides(self.grid, p.kind, p.rot, p.x, p.y + 1)
        if grounded_now:
            # Real-time lock delay (not quantized to the gravity interval).
            self.grounded = True
            self.lock_timer += dt
            if self.lock_timer >= LOCK_DELAY:
                self._lock()
                return
        else:
            self.grounded = False
        self.fall_acc += dt
        interval = fall_interval(self.level)
        piece = self.current
        while self.fall_acc >= interval and self.current is piece and not self.over:
            self.fall_acc -= interval
            if not self._step_down(reward=0):
                break

    def _lock(self) -> None:
        p = self.current
        if p is None:
            return
        self.grid = merged(self.grid, p.kind, p.rot, p.x, p.y)
        grid, n = clear_lines(self.grid)
        self.grid = grid
        if n:
            self.score += LINE_SCORES[n] * self.level
            self.lines += n
            self._update_level()
            self.last_clear = CLEAR_NAMES[n]
        else:
            self.last_clear = ""
        self.spawn()


# ---------------------------------------------------------------------------
# Bot: greedy placement search with a classic evaluation function
# ---------------------------------------------------------------------------

W_AGG_HEIGHT = -0.510066
W_LINES = 0.760666
W_HOLES = -0.35663
W_BUMPINESS = -0.184483


def evaluate_grid(grid: Grid, cleared: int) -> float:
    """Classic Tetris-AI features on the post-clear board.

    heights are measured from the TOPMOST filled cell (standard); holes are
    empty cells below that top within the same column.
    """
    heights = [0] * COLS
    holes = 0
    for x in range(COLS):
        top = None
        for y in range(TOTAL_ROWS):
            if grid[y][x] is not None:
                top = y
                break
        if top is None:
            continue
        heights[x] = TOTAL_ROWS - top
        for y in range(top + 1, TOTAL_ROWS):
            if grid[y][x] is None:
                holes += 1
    agg = sum(heights)
    bump = sum(abs(heights[i] - heights[i + 1]) for i in range(COLS - 1))
    return W_AGG_HEIGHT * agg + W_LINES * cleared + W_HOLES * holes + W_BUMPINESS * bump

def best_placement(grid: Grid, kind: str) -> tuple[float, int, int]:
    """Best (score, rot, x) for dropping `kind` onto `grid`."""
    best_score = -1e18
    best_rot, best_x = 0, (COLS - WIDTHS[kind]) // 2
    for rot in range(4):
        cells = ROTATIONS[kind][rot]
        xs = [cx for cx, _ in cells]
        for px in range(-min(xs), COLS - max(xs)):
            if collides(grid, kind, rot, px, 0):
                continue
            py = 0
            while not collides(grid, kind, rot, px, py + 1):
                py += 1
            g2, cleared = clear_lines(merged(grid, kind, rot, px, py))
            sc = evaluate_grid(g2, cleared)
            if sc > best_score:
                best_score, best_rot, best_x = sc, rot, px
    return best_score, best_rot, best_x


def bot_step(game: Game) -> None:
    """Advance the bot by one atomic move toward its chosen placement."""
    g = game
    p = g.current
    if p is None or g.over or g.paused:
        return

    if g._plan is None:
        s_cur, r_cur, x_cur = best_placement(g.grid, p.kind)
        use_hold = False
        if g.hold is not None and not g.hold_used:
            s_hold, _, _ = best_placement(g.grid, g.hold)
            use_hold = s_hold > s_cur
        if use_hold:
            g.do_hold()  # plan recomputed for the swapped-in piece
            return
        g._plan = (r_cur, x_cur)
        g._plan_failures = 0

    r_target, x_target = g._plan
    if p.rot != r_target:
        cw = (r_target - p.rot) % 4
        if not g.rotate(1 if cw <= 2 else -1):
            g._plan_failures += 1
    elif p.x != x_target:
        if not g.move(1 if x_target > p.x else -1):
            g._plan_failures += 1
    else:
        g.hard_drop()
        return

    if g._plan_failures > 12:  # stuck: pick a fresh placement
        g._plan = None
        g._bot_replans += 1
        if g._bot_replans > 3:
            # Target unreachable (kicks/shifts permanently blocked): lock
            # where we are so the piece always makes progress.
            g.hard_drop()
            return


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

EMPTY_CELL = "  "


def paint_cell(kind: str | None, state: str = "locked") -> str:
    if kind is None:
        return EMPTY_CELL
    return _STYLE[kind][state]


def ghost_y(game: Game) -> int | None:
    p = game.current
    if p is None:
        return None
    gy = p.y
    while not collides(game.grid, p.kind, p.rot, p.x, gy + 1):
        gy += 1
    return gy


def mini_preview(kind: str) -> list[str]:
    """Trimmed spawn matrix as exactly 2 printable rows of 2-cell-wide blocks."""
    cells = ROTATIONS[kind][0]
    xs = [x for x, _ in cells]
    ys = [y for _, y in cells]
    h = max(ys) - min(ys) + 1
    offset = (2 - h) // 2
    rows: list[str] = []
    for r in range(2):
        if r < offset or r - offset >= h:
            rows.append("")
            continue
        y = min(ys) + r - offset
        line = ""
        for x in range(min(xs), max(xs) + 1):
            line += paint_cell(kind, "locked") if (x, y) in cells else EMPTY_CELL
        rows.append(line)
    return rows


def _panel_line(g: Game, i: int) -> str:
    """Right-hand panel content for board row i (0-based)."""
    nxt = g.bag.queue[:3]

    def stat(label: str, value: str) -> str:
        return f"  {C_LABEL}{label}{C_RESET} {C_VALUE}{value}{C_RESET}"

    if i == 0:
        return f"  {C_LABEL}NEXT{C_RESET}"
    if 1 <= i <= 6:
        idx, sub = (i - 1) // 2, (i - 1) % 2
        kind = nxt[idx] if idx < len(nxt) else None
        rows = mini_preview(kind) if kind else ["", ""]
        return "  " + rows[sub]
    if i == 7:
        used = f" {C_DIMTXT}(used){C_RESET}" if g.hold_used else ""
        return f"  {C_LABEL}HOLD{C_RESET}{used}"
    if 8 <= i <= 9:
        rows = mini_preview(g.hold) if g.hold else ["", ""]
        return "  " + rows[i - 8]
    if i == 10:
        return stat("PLAYER", f"{g.player[:12]:>12}")
    if i == 11:
        return stat("SCORE", f"{g.score:>12,}")
    if i == 12:
        return stat("LINES", f"{g.lines:>12}")
    if i == 13:
        return stat("LEVEL", f"{g.level:>12}")
    if i == 14:
        mode = "BOT" if g.bot_on else "YOU"
        extra = "  [PAUSED]" if g.paused else ""
        return stat("MODE", f"{mode:>12}") + extra
    if i == 15:
        return stat("BEST", f"{g.best:>12,}")
    if i == 16:
        return stat("DIFF", f"{g.difficulty:>12}")
    if i == 17 and g.difficulty == "EASY":
        return stat("BATAS", f"{int(g.record_target):>12,}")
    return ""




def render_frame(game: Game) -> str:
    g = game
    out = ["\x1b[H"]
    if g.bot_on:
        mode_tag = f"{C_DIMTXT}[BOT playing - B to take over]{C_RESET}"
    else:
        mode_tag = f"{C_DIMTXT}[YOU playing - B for bot]{C_RESET}"
    out.append(f"{TITLE_GRADIENT}  {mode_tag}\x1b[K")

    gy = ghost_y(g)
    overlay: dict[tuple[int, int], str] = {}
    if g.current is not None and not g.over:
        p = g.current
        for cx, cy in ROTATIONS[p.kind][p.rot]:
            overlay[(p.y + cy, p.x + cx)] = "active"
        if gy is not None and gy != p.y:
            for cx, cy in ROTATIONS[p.kind][p.rot]:
                yy, xx = gy + cy, p.x + cx
                if (yy, xx) not in overlay and g.grid[yy][xx] is None:
                    overlay[(yy, xx)] = "ghost"

    top = HIDDEN_ROWS
    border = f"{C_BORDER}+{'-' * (COLS * 2)}+{C_RESET}"
    for i, row_idx in enumerate(range(top, TOTAL_ROWS)):
        edge = f"{C_BORDER}|{C_RESET}"
        cells = [edge]
        for x in range(COLS):
            v = overlay.get((row_idx, x))
            if v == "ghost":
                kind_at_ghost = g.current.kind if g.current else "I"
                cells.append(paint_cell(kind_at_ghost, "ghost"))
            elif v == "active":
                cells.append(paint_cell(g.current.kind if g.current else "I", "active"))
            else:
                cells.append(paint_cell(g.grid[row_idx][x], "locked"))
        cells.append(edge)
        out.append("".join(cells) + f"\x1b[K{C_RESET}" + _panel_line(g, i))
    out.append(border + f"\x1b[K{C_RESET}" + _panel_line(g, VISIBLE_ROWS))

    out.append("")
    if g.over:
        out.append(f"{C_RED}{'GAME OVER - press R to restart'.center(46)}{C_RESET}\x1b[K")
        for rank, e in enumerate(g.top_scores[:3], 1):
            row = (f"{rank}. {e.get('score', 0):>8,}  {str(e.get('name', '-'))[:8]:<8} "
                   f"{e.get('mode', '?'):<3} {e.get('difficulty', '?')[:1]:<1} {e.get('date', '')}")
            out.append(f"{C_DIMTXT}{row.center(46)}{C_RESET}\x1b[K")
    elif g.last_clear:
        out.append(f"{C_GOLD}{g.last_clear.center(46)}{C_RESET}\x1b[K")
    else:
        out.append("\x1b[K")
    out.append(
        f"{C_DIMTXT}arrows move | up rot | spc drop | C hold"
        f" | B bot | P pause | R restart | Q menu{C_RESET}\x1b[K"
    )
    out.append(
        f"{C_DIMTXT}gg-tetris v2 by {AUTHOR} \u00b7 {GITHUB_URL}{C_RESET}\x1b[K"
    )
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Terminal setup and input
# ---------------------------------------------------------------------------


def enable_ansi() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, OSError):
            pass
    if os.name == "nt":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        kernel32.SetConsoleOutputCP(65001)
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)


_GAMEPLAY_ACTIONS = {"left", "right", "up", "down", "drop", "c"}

try:
    import msvcrt

    def poll_keys(actions: list[str]) -> None:
        while msvcrt.kbhit():
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):  # legacy console arrow prefix
                code = msvcrt.getwch()
                actions.append({"H": "up", "P": "down", "K": "left", "M": "right"}.get(code, ""))
            elif ch == "\x1b":  # VT-style escape sequence (or lone Esc)
                seq = ""
                deadline = time.perf_counter() + 0.01
                while len(seq) < 2 and time.perf_counter() < deadline:
                    if msvcrt.kbhit():
                        seq += msvcrt.getwch()
                    else:
                        time.sleep(0.001)
                if seq in ("[A", "[B", "[C", "[D"):
                    actions.append({"[A": "up", "[B": "down", "[C": "right", "[D": "left"}[seq])
                elif seq == "":
                    actions.append("esc")
            elif ch in ("\r", "\n"):
                actions.append("enter")
            elif ch == "\x03":
                actions.append("quit")
            elif ch == " ":
                actions.append("drop")
            elif ch.lower() in "wasdbprqc":
                actions.append(ch.lower())
            elif ch.isdigit():
                actions.append(ch)
            elif ch in ("\x08", "\x7f"):
                actions.append("backspace")
            elif ch.isprintable():
                actions.append("char:" + ch)
except ImportError:  # POSIX fallback
    import select

    def poll_keys(actions: list[str]) -> None:  # type: ignore[misc]
        dr, _, _ = select.select([sys.stdin], [], [], 0)
        if not dr:
            return
        ch = sys.stdin.read(1)
        if ch == "\x1b":
            seq = ""
            deadline = time.perf_counter() + 0.01
            while len(seq) < 2 and time.perf_counter() < deadline:
                if select.select([sys.stdin], [], [], 0.005)[0]:
                    seq += sys.stdin.read(1)
            if seq in ("[A", "[B", "[C", "[D"):
                actions.append({"[A": "up", "[B": "down", "[C": "right", "[D": "left"}[seq])
            elif seq == "":
                actions.append("esc")
        elif ch in ("\r", "\n"):
            actions.append("enter")
        elif ch == "\x03":
            actions.append("quit")
        elif ch == " ":
            actions.append("drop")
        elif ch.lower() in "wasdbprqc":
            actions.append(ch.lower())
        elif ch.isdigit():
            actions.append(ch)
        elif ch in ("\x08", "\x7f"):
            actions.append("backspace")
        elif ch.isprintable():
            actions.append("char:" + ch)


def apply_action(g: Game, action: str) -> bool:
    """Apply one key action. Returns False when the game should quit."""
    if action == "":
        return True
    if action == "quit":
        return False
    if action == "b":
        g.bot_on = not g.bot_on
        g._plan = None
        return True
    if action == "r":
        g.reset()
        return True
    if action == "p":
        g.paused = not g.paused
        return True
    # Seamless takeover: a gameplay key while the bot drives switches to YOU.
    if g.bot_on and action in _GAMEPLAY_ACTIONS:
        g.bot_on = False
        g._plan = None
    if action == "left":
        g.move(-1)
    elif action == "right":
        g.move(1)
    elif action == "up":
        g.rotate(1)
    elif action == "down":
        g.soft_drop()
    elif action == "drop":
        g.hard_drop()
    elif action == "c":
        g.do_hold()
    return True


# ---------------------------------------------------------------------------
# Selftest: logic assertions + headless bot benchmark
# ---------------------------------------------------------------------------

BENCH_SEEDS = 10
BENCH_PIECE_CAP = 1200


def extra_checks(check) -> None:
    """Menu navigation + difficulty wiring (called from selftest)."""
    n = len(MAIN_MENU)
    check("menu: down moves forward", menu_move(0, "down", n) == 1)
    check("menu: up wraps to last", menu_move(0, "up", n) == n - 1)
    check("menu: down wraps to first", menu_move(n - 1, "down", n) == 0)
    check("menu: PLAY first on main", MAIN_MENU[0][0] == "PLAY" and len(DIFF_MENU) == 4)
    check("difficulty: table matches menu",
          [d[0] for d in DIFF_MENU[:3]] == list(DIFFICULTIES))
    g = Game(seed=1, bot=True, record_scores=False, difficulty="HARD")
    check("difficulty: HARD starts level 8", g.level == 8 and g.start_level == 8)
    check("difficulty: gravity curve scales", fall_interval(8) < fall_interval(1))
    check("easy: first run starts gentle", adaptive_easy_level(0, 0) == 1)
    check("easy: old record stays in levels 1-3",
          adaptive_easy_level(5_000, 0) == 3 and adaptive_easy_level(20_000, 20_000) == 3)
    check("easy: passing the old record starts level 4",
          adaptive_easy_level(20_001, 20_000) == 4)
    check("easy: score above record keeps ramping",
          adaptive_easy_level(25_000, 20_000) > 4)
    ge = Game(seed=1, record_scores=False, difficulty="EASY", player="tester")
    ge.record_target = 12_345
    ge.score = ge.record_target + 1
    ge._update_level()
    check("easy: game wiring uses the frozen record target", ge.level == 4)
    check("ui: EASY panel shows its score target", "BATAS" in _panel_line(ge, 17))
    check("menu: PLAYER item exists", any(it[0] == "PLAYER" for it in MAIN_MENU))
    check("player: sanitizer strips junk", sanitize_player_name("  gi an-99!@ ") == "GI AN-99")
    check("player: empty becomes PLAYER", sanitize_player_name("!!!") == "PLAYER")
    check("player: length capped", len(sanitize_player_name("abcdefghijklmnopqrstuvwxyz")) == MAX_NAME_LEN)
    gp = Game(seed=1, record_scores=False, player="tester")
    ep = gp._score_entry()
    check("player: entry carries name+mode",
          ep["name"] == "TESTER" and ep["mode"] in ("YOU", "BOT"))
    check("ui: name entry echoes buffer", "ABC" in render_name_entry("ABC"))
    check("ui: menu shows current player", "sekarang: GIAN" in render_menu("main", 0, "GIAN"))
    check("ui: panel shows player row", "PLAYER" in _panel_line(gp, 10))
    rendered_cells = [paint_cell(kind, state) for kind in _KIND_HEX
                      for state in ("active", "locked", "ghost")]
    check("ui: every block stays exactly two columns",
          all(_visible_len(cell) == 2 for cell in rendered_cells))
    check("ui: filled blocks include a contrasting outline",
          all("48;2" in paint_cell(kind, state) and "\u258c\u2590" in paint_cell(kind, state)
              for kind in _KIND_HEX for state in ("active", "locked")))
    check("ui: ghost blocks stay hollow",
          all("48;2" not in paint_cell(kind, "ghost") and
              "\u258f\u2595" in paint_cell(kind, "ghost") for kind in _KIND_HEX))


def selftest() -> int:
    failures: list[str] = []

    def check(name: str, cond: bool) -> None:
        print(f"[{'PASS' if cond else 'FAIL'}] {name}")
        if not cond:
            failures.append(name)

    # 1. Bag composition: every 7 draws contain each kind exactly once.
    bag = Bag(random.Random(1))
    got = sorted(bag.next_kind() for _ in range(7))
    check("bag: 7 draws contain each kind once", got == sorted(_KIND_HEX))

    # 2. Collision against walls and floor.
    grid = new_grid()
    check("collision: left wall", collides(grid, "T", 0, -2, 0))
    check("collision: right wall", collides(grid, "T", 0, COLS - 1, 0))
    check("collision: floor", collides(grid, "T", 0, 4, TOTAL_ROWS))

    # 3. Merge + line clear.
    grid = new_grid()
    for x in range(COLS):
        grid[TOTAL_ROWS - 1][x] = "I"
    grid[TOTAL_ROWS - 1][4] = None  # single-cell gap
    g2 = merged(grid, "T", 2, 3, TOTAL_ROWS - 2)  # T pointing down plugs the gap
    g2, n = clear_lines(g2)
    check("clear: full row removed and shifted", n == 1 and all(c is None for c in g2[TOTAL_ROWS - 1]))

    # 4. Scoring through the real lock path.
    game = Game(seed=7)
    game.level = 3
    for y in range(TOTAL_ROWS - 1, TOTAL_ROWS - 4, -1):
        for x in range(COLS):
            game.grid[y][x] = "J"
        if y != TOTAL_ROWS - 1:
            game.grid[y][9] = None  # permanent hole keeps support rows incomplete
    for x in range(3, 7):  # gap of 4 for a horizontal I
        game.grid[TOTAL_ROWS - 1][x] = None
    game.current = Piece("I")
    game.current.x = 3
    game.current.y = TOTAL_ROWS - 2
    game._lock()
    check("scoring: single x level 3 = 300", game.score == 300 and game.lines == 1)

    # 5. Hard drop lands on the floor and pays 2/cell.
    game = Game(seed=7)
    dist = game.hard_drop()
    landed = any(c is not None for c in game.grid[TOTAL_ROWS - 1])
    check("hard drop: reaches bottom row", dist > 0 and landed)
    check("hard drop: score is 2/cell", game.score >= dist * 2)

    # 6. Hold swaps and locks until the next piece.
    game = Game(seed=7)
    first = game.current.kind
    game.do_hold()
    swapped_ok = game.hold == first and game.hold_used and game.current is not None
    second = game.current.kind if game.current else None
    game.do_hold()
    still_same = game.current is not None and game.current.kind == second
    check("hold: swaps current with reserve", swapped_ok)
    check("hold: locked out until next spawn", still_same)

    # 7. Wall kick: T rotates beside the left wall thanks to kicks.
    game = Game(seed=7)
    game.current = Piece("T")
    game.current.x = 0
    game.current.y = 5
    check("kick: T rotates beside left wall", game.rotate(1))

    # 8. Mode takeover: gameplay key during bot play hands control to YOU.
    game = Game(seed=7)
    game.bot_on = True
    x_before = game.current.x if game.current else 0
    apply_action(game, "left")
    took_over = (
        not game.bot_on
        and game.current is not None
        and game.current.x == x_before - 1
    )
    check("modes: move key takes over from bot", took_over)
    apply_action(game, "b")
    check("modes: B toggles back to bot", game.bot_on)

    # 9. High-score persistence roundtrip against a temp file.
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        hs_path = Path(td) / "hs.json"
        save_score({"score": 500, "lines": 4, "level": 1, "mode": "YOU", "date": "t"}, hs_path)
        save_score({"score": 900, "lines": 6, "level": 2, "mode": "BOT", "date": "t"}, hs_path)
        top = load_scores(hs_path)
    check("scores: roundtrip sorted desc", [e["score"] for e in top] == [900, 500])

    # 9b. Player profile persistence: roundtrip + corrupt-file tolerance.
    with tempfile.TemporaryDirectory() as td:
        pl_path = Path(td) / "players.json"
        check("player: unset before first save", resolve_initial_player("", pl_path) == "")
        save_current_player("gi an-99!@", pl_path)
        save_current_player("ace", pl_path)
        data = load_players(pl_path)
        check("player: roundtrip sanitized", "GI AN-99" in data["players"])
        check("player: current is most recent",
              data["current"] == "ACE" and resolve_initial_player("", pl_path) == "ACE")
        check("player: dedupe keeps one entry", data["players"].count("ACE") == 1)
        pl_path.write_text('{"current": "gian", "players": null}', encoding="utf-8")
        check("player: null players list tolerated",
              load_players(pl_path) == {"current": "GIAN", "players": []})
        pl_path.write_text("{corrupt json", encoding="utf-8")
        check("player: corrupt file tolerated",
              load_players(pl_path) == {"current": "", "players": []})

    ap = build_parser()
    check("cli: --difficulty launches straight when explicitly passed",
          ap.parse_args([]).difficulty is None
          and ap.parse_args(["--difficulty", "HARD"]).difficulty == "HARD")

    # 10. Bot benchmark: headless games must clear a respectable number of lines.
    t0 = time.perf_counter()
    results = []
    for seed in range(BENCH_SEEDS):
        g = Game(seed=seed, bot=True, record_scores=False)
        guard = 0
        while not g.over and g.piece_count <= BENCH_PIECE_CAP and guard < 200_000:
            bot_step(g)
            g.tick(1.0)
            guard += 1
        results.append((g.lines, g.score, g.piece_count))
    elapsed = time.perf_counter() - t0
    avg_lines = sum(r[0] for r in results) / len(results)
    min_lines = min(r[0] for r in results)
    for seed, (ln, sc, pc) in enumerate(results):
        print(f"      bot seed={seed}: lines={ln} score={sc:,} pieces={pc}")
    print(f"      benchmark: avg_lines={avg_lines:.0f} min_lines={min_lines} in {elapsed:.1f}s")
    check(f"bot: avg lines {avg_lines:.0f} > 150 across {BENCH_SEEDS} seeds", avg_lines > 150)

    extra_checks(check)
    verdict = "ALL TESTS PASSED" if not failures else "SELFTEST FAILED: " + ", ".join(failures)
    print(f"\n{verdict}")
    return 0 if not failures else 1


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------


def run(seed: int | None, start_bot: bool, start_difficulty: str | None = None,
        player: str = "") -> None:
    enable_ansi()
    old_termios = None
    if os.name != "nt":
        import termios as _termios
        import tty as _tty

        old_termios = _termios.tcgetattr(sys.stdin.fileno())
        _tty.setraw(sys.stdin.fileno())
    sys.stdout.write("\x1b[?25l\x1b[2J")  # hide cursor, clear screen

    cfg_bot = start_bot
    cfg_seed = seed
    cfg_diff = start_difficulty if start_difficulty in DIFFICULTIES else "MEDIUM"
    starts_in_game = start_bot or seed is not None or start_difficulty is not None
    screen = "game" if starts_in_game else "menu"
    page = "main"
    sel = 0
    cur_player = sanitize_player_name(player) if player.strip() else ""
    name_buf = ""
    pending = ""  # "" = only update player; "diff" = continue to difficulty page
    game: Game | None = None
    if starts_in_game:
        game = Game(seed=cfg_seed, bot=cfg_bot, difficulty=cfg_diff, player=cur_player)

    last_frame = ""
    try:
        prev = time.perf_counter()
        while True:
            now = time.perf_counter()
            dt = min(now - prev, 0.1)
            prev = now

            actions: list[str] = []
            poll_keys(actions)
            for a in actions:
                if a == "" :
                    continue
                if a == "quit":
                    raise KeyboardInterrupt
                if screen == "menu":
                    items = MAIN_MENU if page == "main" else DIFF_MENU
                    if a == "esc":
                        if page == "diff":
                            page, sel = "main", 0
                        else:
                            raise KeyboardInterrupt
                    elif a in ("up", "down"):
                        sel = menu_move(sel, a, len(items))
                    elif a == "enter" or (a.isdigit() and a != "0"):
                        if a.isdigit():
                            idx = int(a) - 1
                            if idx >= len(items):
                                continue
                            sel = idx
                        sel = max(0, min(sel, len(items) - 1))
                        label = items[sel][0]
                        if page == "main":
                            if label == "PLAY":
                                cfg_bot = False
                                if not cur_player:
                                    screen, name_buf, pending = "name", cur_player, "diff"
                                else:
                                    page, sel = "diff", 0
                            elif label == "WATCH BOT":
                                cfg_bot = True
                                if not cur_player:
                                    screen, name_buf, pending = "name", cur_player, "diff"
                                else:
                                    page, sel = "diff", 0
                            elif label == "PLAYER":
                                screen, name_buf, pending = "name", cur_player, ""
                            elif label == "ABOUT":
                                screen = "about"
                            else:
                                raise KeyboardInterrupt
                        else:
                            if label == "BACK":
                                page, sel = "main", 0
                            else:
                                cfg_diff = label
                                game = Game(seed=cfg_seed, bot=cfg_bot, difficulty=cfg_diff,
                                            player=cur_player)
                                screen = "game"
                elif screen == "about":
                    screen, page, sel = "menu", "main", 0
                elif screen == "name":
                    player_sel = next(i for i, it in enumerate(MAIN_MENU) if it[0] == "PLAYER")
                    if a == "esc":
                        screen, page, sel = "menu", "main", player_sel
                    elif a == "enter" and name_buf.strip():
                        cur_player = save_current_player(name_buf)["current"]
                        if pending == "diff":
                            screen, page, sel = "menu", "diff", 0
                        else:
                            screen, page, sel = "menu", "main", player_sel
                        name_buf, pending = "", ""
                    elif a == "backspace":
                        name_buf = name_buf[:-1]
                    elif a.startswith("char:") and len(name_buf) < MAX_NAME_LEN:
                        name_buf += a[5:]
                    elif a == "drop" and len(name_buf) < MAX_NAME_LEN:
                        name_buf += " "
                    elif (len(a) == 1 and len(name_buf) < MAX_NAME_LEN
                          and (a.isdigit() or a.lower() in "wasdbprqc")):
                        name_buf += a.upper()
                else:  # in game
                    if a == "q":
                        game = None
                        screen, page, sel = "menu", "main", 0
                    else:
                        apply_action(game, a)

            if screen == "game":
                if game is None:
                    game = Game(seed=cfg_seed, bot=cfg_bot, difficulty=cfg_diff,
                                player=cur_player)
                if game.bot_on and not game.paused and not game.over:
                    bot_step(game)
                game.tick(dt)
                frame = render_frame(game)
            elif screen == "about":
                frame = render_about()
            elif screen == "name":
                frame = render_name_entry(name_buf)
            else:
                frame = render_menu(page, sel, cur_player)

            if frame != last_frame:
                sys.stdout.write(frame)
                sys.stdout.flush()
                last_frame = frame
            time.sleep(0.016)
    except KeyboardInterrupt:
        pass
    finally:
        if old_termios is not None:
            import termios as _termios

            _termios.tcsetattr(sys.stdin.fileno(), _termios.TCSADRAIN, old_termios)
        stats = ""
        if game is not None:
            stats = f" | player: {game.player} | score: {game.score:,}  lines: {game.lines}  level: {game.level}"
        sys.stdout.write(f"\x1b[?25h\ngg-tetris v2 by {AUTHOR} - {GITHUB_URL}{stats}\n")
        sys.stdout.flush()


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="gg-tetris v2: terminal Tetris, YOU vs BOT, 3 difficulties")
    ap.add_argument("--bot", action="store_true", help="start in BOT mode (default: YOU)")
    ap.add_argument("--seed", type=int, default=None, help="deterministic piece sequence")
    ap.add_argument("--difficulty", choices=list(DIFFICULTIES), default=None,
                    help="starting difficulty (launches straight into game)")
    ap.add_argument("--selftest", action="store_true", help="run tests + bot benchmark and exit")
    ap.add_argument("--player", default="", help="player name recorded in highscores")
    return ap


def main() -> int:
    args = build_parser().parse_args()
    if args.selftest:
        return selftest()
    player = resolve_initial_player(args.player)
    run(args.seed, args.bot, args.difficulty, player)
    return 0


if __name__ == "__main__":
    sys.exit(main())
