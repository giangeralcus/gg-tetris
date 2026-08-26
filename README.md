<p align="center">
  <img src="assets/logo.png" alt="gg-tetris logo" width="220">
</p>

# gg-tetris

Terminal Tetris dengan **dua mode** — YOU atau BOT — menu berwarna, tiga tingkat kesulitan, profil pemain, dan seamless takeover. Python stdlib only, tanpa dependensi. Windows-first (ANSI truecolor), jalan juga di macOS/Linux.

Author: **Gian** · [github.com/giangeralcus/gg-tetris](https://github.com/giangeralcus/gg-tetris)

## Menu

Jalankan tanpa argumen dan kamu dapat main menu berwarna:

| Item | Efek |
|---|---|
| **PLAY** | buka submenu difficulty, lalu kamu main manual |
| **PLAYER** | atur nama pemain aktif (tersimpan di `players.json`) |
| **WATCH BOT** | pilih difficulty, lalu AI main sendiri secara visible |
| **ABOUT** | info game, author, link GitHub |
| **QUIT** | keluar |

Navigasi: `↑↓`/`W S` pilih, `Enter` OK, tombol angka `1-9` untuk lompat cepat, `Esc` kembali/keluar. Dari dalam game, tekan `Q` untuk kembali ke menu.

Kalau belum ada pemain aktif, memilih PLAY/WATCH BOT otomatis membuka layar **input nama** dulu.

## Pemain & Highscore

- Nama pemain disimpan di `players.json` (`current` + daftar riwayat, maks 20).
- Aturan nama: otomatis UPPERCASE, hanya `A-Z 0-9 spasi - _ .`, maks 12 karakter; input kosong/kotor jadi `PLAYER`.
- Setiap game over mencatat highscore berisi **score / lines / level / mode / difficulty / nama pemain / tanggal** ke `highscores.json` (top 10).
- Saat game over, top-3 leaderboard tampil dengan kolom nama.
- Panel samping menampilkan baris **PLAYER** pemain aktif.

## Difficulty

| Pilihan | Mulai level | Karakter |
|---|---|---|
| EASY | 1 | santai |
| MEDIUM | 4 | standar |
| HARD | 8 | cepat |

Naik level tiap 10 lines dari starting level tersebut (tidak pernah turun di bawahnya); kurva gravitasi mengikuti guideline resmi.

## Dua Mode + Takeover

- **YOU**: kontrol penuh (default lewat PLAY).
- **BOT**: AI menyetir setiap piece secara real-time.
- Saat BOT main, tekan tombol gerak apa pun (arrow/WASD/space/C) → **instan take over** ke mode YOU.
- Tekan `B` kapan pun untuk bolak-balik YOU <-> BOT.
- Gravitasi otomatis dijeda selama BOT yang menyetir, jadi setiap placement dieksekusi persis seperti rencananya.


## Run

```bash
python tetris.py                          # main menu
python tetris.py --bot                    # langsung mode BOT (MEDIUM)
python tetris.py --difficulty HARD        # flag start langsung
python tetris.py --seed 42                # urutan piece deterministik
python tetris.py --player GIAN            # set nama pemain + langsung tersimpan
python tetris.py --selftest               # logic tests + benchmark 10 seed
```

Python 3.10+. Tidak perlu pip install.
Windows: jalankan sekali `powershell -NoProfile -ExecutionPolicy Bypass -File make-shortcut.ps1` untuk membuat shortcut Desktop `gg-tetris.lnk`.


## Fitur

- SRS rotation + wall kicks, 7-bag randomizer, ghost piece, hold queue
- Guideline scoring (100/300/500/800 x level), lock delay real-time 500 ms dengan move-reset (cap 15)
- Profil pemain persist di `players.json`; high-score persist di `highscores.json`: top 10 dengan score/lines/level/mode/difficulty/nama/tanggal — kedua file tahan korupsi (fallback aman kalau JSON rusak)
- Panel samping: PLAYER / SCORE / LINES / LEVEL / BEST / MODE / DIFF
- Palet truecolor: piece aktif bold, locked digelapkan, ghost samar satu-hue, judul gradien, rainbow bar

## Keys (dalam game)

| Key | Action |
|---|---|
| Left/Right atau A/D | move |
| Up atau W | rotate CW |
| Down atau S | soft drop |
| Space | hard drop |
| C | hold |
| B | toggle BOT/YOU |
| P | pause |
| R | restart |
| Q | kembali ke menu |
| Ctrl+C | keluar aplikasi |

### Keys (layar input nama)

| Key | Action |
|---|---|
| A-Z 0-9 spasi `- _ .` | ketik nama (maks 12) |
| Backspace | hapus karakter |
| Enter | simpan (butuh minimal 1 karakter) |
| Esc | batal, kembali ke menu |

## Cara kerja bot

Greedy search semua rotasi x kolom untuk piece aktif (dan hold), drop tiap kandidat ke papan simulasi, lalu dinilai dengan fitur klasik:

- aggregate stack height (diukur dari blok TERATAS per kolom)
- completed lines
- holes (sel kosong di bawah blok teratas)
- bumpiness

Bobot: `-0.510066 / +0.760666 / -0.35663 / -0.184483`. Placement dieksekusi lewat gerakan publik yang sama dengan manusia (rotate/move/hard-drop).

## Verifikasi

`python tetris.py --selftest` menjalankan **34 assertions** (bag, collision, line clear, scoring via lock path asli, hard drop, hold, wall kick, takeover mode, roundtrip highscore tahan-korupsi, roundtrip profil pemain + toleransi file korup, sanitasi nama, wiring UI player, navigasi menu, wiring difficulty) lalu benchmark **10 game headless**: rilis ini mencatat rata-rata **410 lines** (min 138, skor hingga 1.34 juta) sebelum melaporkan `ALL TESTS PASSED`.
