# Son Son II (PC Engine) → Genesis port notes

Source: `arcade/Son_Son_II_J_TEng.pce` (HuCard, 256 KiB, English patch;
sha1 3b9e8d71942cb51a32cf62a1b84596249d991dc0). Son Son II is a PC Engine
title (NEC Avenue 1989), not an arcade board. It shares this cartridge with
SonSon via the game chooser (`src/game_select.c`).

## Tooling (tools/ss2)

| Tool | Purpose |
| --- | --- |
| `huc6280.py`, `pce.py`, `render.py` | Offline research model: HuC6280 interpreter + VDC/VCE/pad/timer, renderer. Never part of the cartridge. **Do not use MAME** (owner's instruction). |
| `run.py ROM OUT FRAMES a-b:KEYS...` | Scripted play, PNG frames. Keys `U D L R 1 2 S N` (N = RUN). |
| `snapshot.py` | Deterministic stage-1 start snapshot (frame 1560) cached in `out/ss2/`. |
| `disas.py BANK:ADDR [n] [mpr overrides]` | Disassembler with MPR context. Full bank dumps live in `out/ss2/bankNN.asm`. |
| `watch.py`, `coverage.py` | Who writes a RAM address; executed-code coverage. |
| `capture_pairs.py OUT FRAMES SCRIPT [ENTRY EXIT]` | Work-RAM before/after a routine call each frame (default: player update `00:EC57..EC5A`). |
| `hosttest/run.sh PAIRS [ROUTINE]` | Replays pairs through native C on the host (ASan/UBSan) and diffs all 8 KiB (zp $26-$3F scratch and stack page masked). |
| `gen_ss2.py` | Converter → `src/ss2_data.c`, `src/ss2_rom.c`, `inc/ss2_data.h`. |
| `shot.py FRAMES SCRIPT SHOTS` | Headless Genesis Plus GX (libretro core via dlopen) captures of `out/rom.bin`. Keys `U D L R S a b c`. |
| `capture_vbl.py OUT K FRAMES SCRIPT [WX WY]` | VBlank-to-VBlank pairs (multi-frame sequences such as doors); replay with `SS2_CONTINUOUS=1 hosttest/run.sh PAIRS ss2_frame_vbl`. WX WY teleports the player first. |
| `capture_sprset.py` | Pairs around the sprite-set loaders `$774F/$77A5/$77D0`. |
| `gen_shop.py` | Shop scene background (from a saved research-model shop screen, `research/npc/cap.py SAVE=240 SAVEPKL=out/ss2/shop_s1.pkl`) -> `src/ss2_shop_data.c`. |
| `research/bank05,09,17/` | The enemy agents' spawn lists, injected captures and replays. |
| `research/ending/` | The ending (`cap.py`: injected at a frame start of stage 7 with PC = `$F617`; `runs.sh` A/B captures, S the screen pickles `out/ss2/end_*.pkl`); replay `ss2_frame_vbl_ending`. |
| `research/npc/` | Townsperson/shop captures (`cap.py`: townspeople spawn only off-screen, so a two-phase warp; `runs.sh` the 38 recorded conversations and shop visits with RAM pokes for money/flags; `rep.sh`, `difsum.py`). Replays use `SS2_MASK_SOUND=1` (the host build has no sound driver). |

## Architecture decisions

* **State image.** Native logic runs over `ss2_ram[0x2000]`, laid out as the
  HuCard work RAM (`inc/ss2_ram.h`, named accessors). Reason: byte carry chains,
  shared arrays and out-of-range indexing (e.g. `$22C7-1` with no hitter) match
  the source exactly and validation is a byte diff. This is native C, not CPU
  emulation.
* **Control flow** mirrors source routine boundaries: JMP = tail call,
  JSR = call. Each block cites its source address.
* **Unported paths** call `ss2_unported(addr)`; the host test reports frames
  that reach them instead of passing silently.
* **Tables** are read through `ss2_rom_byte()` with the gameplay MPR mapping
  (banks 1-4 at $4000-$BFFF, bank 9 at $C000, bank 0 at $E000) from
  `src/ss2_rom.c` (banks 0,1,2,3,4,6,7,9). Trim to used tables later.
* **Display**: H32. PCE frame 256x240 = 8 black lines + 48-line HUD +
  184-line playfield. Genesis drops the black band and the bottom 8 lines; HUD
  in the window plane (rows 0-5). Genesis line g shows PCE line g+8; playfield
  vscroll = cam_y + 13 (i.e. world y at line 48 = cam_y + 61).
* **Palettes** (stage 1): all PCE palettes use 8 entries. BG palettes 5-15 →
  Genesis lines 0-1 (exhaustive partition + weighted closest-colour merge,
  visually indistinguishable); sprites + HUD → lines 2-3 (lossless, 25 colours).

## Source formats (verified)

* Stage map: bank `0x0C | s>>1`, offset `(s&1)*0x1000`; 8x8 screens of 8x8
  metatile bytes; world 2048 px square, wrapping. 704/704 live BAT cells match.
* Metatiles: bank `6 | s>>2` at `$C000`+ (`$5D/$5E`), 8 bytes = 4 blocks
  (TL TR BL BR) of `(b0, b1)`; tile `0x180+0xC0+((b0+6)&F8)*4+((b0+6)&7)*2`,
  palette `b1>>4`, collision attribute `b1&0F`.
* Collision attributes (bank 3 `$8307`): 0 empty, 2 climbable vine (passable,
  sets `$61`), 3 solid + `$62` (jump-kind change), 4 solid hazard (`$63`),
  other non-zero solid.
* Stage tiles: list at bank 1 `$548F` (7 stages) of (bank, blocks, addr);
  0x60-byte 3bpp 16x16 blocks loaded to VRAM `$1800` as an 8-wide block grid.
* Palettes: BG 0-4 common at ROM `0x2000`, stage BG 5-15 via table at ROM
  `0x20D0`; sprite 0-7 common at `0x2050`, stage sprite 8-15 via `0x25AE`.
* Player frames: bank `0x10`, 0x180-byte 32x32 3bpp frames (21); animation
  table bank 9 `$DB23` (set `$22B2`, state `$22D8`, step `($22B3>>3)&3`,
  entries `(ptr lo, ptr hi, attr hi)`).
* Pad: `$16` held / `$20` pressed; bits L D R U Run Sel II I. Run+Select = reset.

## Display additions (renderer, src/ss2_main.c)

* **Dialogue window / HUD icons.** Logic queues map writes in
  `ss2_bat_queue` (PUT at a world tile, RESTORE a rectangle from the map,
  HUD icon table). Window cells (PCE BG tiles `$180+ch`, palette 1) go into
  the plane A ring; glyph tiles are uploaded on demand into tiles
  1440-1535 (SGDK's font slots, unused in SS2). Item-box icons (`$BADE`
  tables `$4E07`-`$4EB3`) are resident after the sprite tiles.
* **Plane B** shares plane A's map (`$E000`) and scroll, so it sits
  invisibly behind it; its table area `$C000-$CFFF`, `$D800-$DFFF` (under
  the H40 window) and `$F600-$FFFF` hold the glyph cache (tiles 1504-1567),
  resident icons (1568-1663) and the run-time sprite cache. On exit
  plane B returns to `$C000` (SGDK reloads its font there for SonSon) and
  `$D800-$DFFF` is cleared.
* **Run-time sprite cells.** Static tables cover the cells the stage's own
  sprite sets load. Cells whose source (`ss2_cell_bank/src`) differs from
  that default (interiors `$77A5`, `$77D0`, staff `$79F7`), and palette 13
  after a door loads an interior palette (`ss2_pal13_variant`), are
  converted on demand from the HuCard pattern through per-stage colour
  maps (`spr_cmap`, `spr_cmap13`; nearest colours where a palette is not in
  the stage fit) into 8-tile blocks (18 at `$D800`/`$F600`, LRU, at most 4
  conversions per frame).

* **Shop scene** (`ss2_shop_screen`): the source's shop picture (one for
  all shops; camera 0, BAT rows 7-29 = world tiles) replaces plane A and
  CRAM lines 0-1; prices and the staff digit are ported BAT writes; the
  shopkeeper, goods icons and cursor are built into the sprite table.
* **Boot path**: normal builds power on into the native title
  (`ss2_power_on`); `-D SS2_DBG_*` builds start a stage from its research
  bootstrap. The title scene (`gen_title.py`: tile table keyed by BAT word,
  4 CRAM lines, sprite colour maps; intro sprite palettes `$4A6C`) shows the
  BAT full screen while `$2201` bit 2 (raster split) is off.
* **Diagnostic builds** (`build_native.py -D ...`): `SS2_DBG_STAGE=k`,
  `SS2_DBG_WX/WY` (teleport), `SS2_DBG_NPC_X/Y` + `SS2_DBG_P2X/Y` (two-phase
  warp so off-screen spawners fire), `SS2_DBG_LOCK7F`, `SS2_DBG_KEY`,
  `SS2_DBG_MAGIC=n`, `SS2_DBG_CLOUD`. `SS2_DBG_FLOW=1|2|3|4` (normal boot;
  `SS2_DBG_FLOW_AT` frames, default 120, after the HUD split first shows:
  stage clear, kill the player, kill with the revive charm, clear stage 7
  into the ending: with `SS2_DBG_STAGE=6`).

## Tasks (bank 0 $E1A5 scheduler) -- src/ss2_task.c

Four slots in zp $00+4n: state (0 free, 1 waiting, 2 running, 4 ready, 8
new entry), timer, resume data. VBlank IRQ counts waits down ($E14B); the
idle loop resumes ready slots from slot 0 after every yield. During play:
slot 0 main loop ($EC3B: $FDD9 pause, body $EC42-$EDA2, then if no
VBlank yet: wait 1, $FE5A weapon box, $EDB7 flash, loop), slot 1 title RUN
handler idling at $E2A6, slot 3 score task ($FD05). Native slots are
coroutines (68000 register swap / host ucontext); `ss2_wait(n)` = $E1FE,
`ss2_task_restart(fn)` = the source's "LDX #$xx / TXS" restarts (e.g. a
door ends with PLA x4 / JMP $EDB0). Host replay modes: per-frame
(`ss2_frame_tick_then_vblank`) and continuous through the real scheduler
(`SS2_CONTINUOUS=1 ... ss2_frame_coro`), and VBlank-bracketed
(`ss2_frame_vbl`). `ss2_busy(n)` models source work that holds the CPU
across n VBlanks without yielding (the `$EBE1` redraw crosses 5): VBlanks
count, no other task runs. A restart records the new entry and the
scheduler rebuilds the slot's context from its own stack (building it on
the stack still in use corrupted the return path).

## Frame structure (bank 0)

Per frame: VBlank IRQ (pad $FEDE, $12++, $14=0, task countdown, sound
ring pop + driver tick -- the raster-split IRQ path runs sound every
gameplay frame), then slot 0 (player, frame select, clock, spawn scan
$E845->$BC10, objects $ED0D, trail, spark, respawn timers, HUD bars),
slot 3 (seed advance, score/money awards, extra life, hi-score).

## Parallel work (agents, isolated worktrees)

Per-bank object code lives in its own file so branches merge cleanly:
ss2_obj05.c + ss2_objfix.c (bank 5, fixed bank 3), ss2_obj17.c +
ss2_obj07.c + ss2_objfix4.c (banks $17/$07, fixed bank 4), ss2_obj09.c +
ss2_obj0f.c + ss2_obj1f.c. Sound driver: ss2_sound*.c (see SOUND.md).

## Toolchain hazard

GCC 16.1 -O3/LTO emits `move.b (aN)+,d(aN,...)` for some copy loops; the
68000 updates aN before computing the destination (bytes land one too
high). Hit: SS2 RAM bootstrap copy, Z80 list copy, SGDK libmd Z80_upload
(also in SonSon v1.0: SEGA chant PCM driver load). tools/check_autoinc_hazard.py
runs after each link; keep load and store separate (empty asm barrier).

## Performance (2026-10-24)

Measured headless with Genesis Plus GX (`tools/ss2/gpgx_shot.c`), never MAME.

* **Frame rate**: `SS2_TRACE` + `SS2_TRACE_LOOP` (= `ss2_loop_n`) log the
  frame-loop counter per refresh; a refresh where it does not move is a
  missed presentation. `SS2_AUTOPLAY_LOOP=N` plays a fixed pattern (walk
  right, attack, jump) indexed by the game's own loop counter;
  `SS2_LIFE=1` refills life so a run stays in gameplay. Stage builds
  (`-D SS2_DBG_STAGE=k`) start each stage directly.
* **Section costs**: `-D SS2_TPROF` records scanlines per section per pass
  (`ss2_prof_mark`, `ss2_tp_last[24]`, `SS2_TRACE_PROF`) and event counts
  (`ss2_tc_last`, `SS2_TRACE_COUNT`).
* **PC sampling**: `-D SS2_TPROF -D SS2_TPROF_PC -D PROF_HINT` replaces the
  raster band with an H-int every 4 lines that stores the interrupted PC
  (`SS2_TRACE_PCRING`, `SS2_PCOUT`); map with `m68k-elf-addr2line`. Visible
  lines only: work done during VBlank (sound) is under-sampled.
* **Logic changes**: `tools/ss2/hosttest/ab.sh BASE_ROOT [DATA]` replays
  every recorded trace through the old and new logic and requires
  byte-identical RAM after each frame (62 traces).

Stage frame rates with the player kept alive (autoplay, 7,800 refreshes):

| | S1 | S2 | S3 | S4 | S5 | S6 | S7 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| before | 59.3 | 33.0 | 56.5 | 55.0 | 56.9 | 38.6 | 37.4 |
| after  | 59.5 | 33.1 | 57.6 | 56.2 | 57.2 | 50.6 | 42.1 |

Second round, same route in both builds (`SS2_AUTOPLAY_ABS=60`: the play
pattern indexed by the absolute loop pass; earlier runs drifted apart as
timing changed):

| | S1 | S2 | S3 | S4 | S5 | S6 | S7 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 41f2bb8 | 59.0 | 32.9 | 60.0 | 55.6 | 35.8 | 46.5 | 41.0 |
| round 2 | 59.7 | 35.6 | 60.0 | 57.0 | 36.9 | 54.6 | 43.9 |
| round 3 | 59.7 | 35.4 | 60.0 | 56.9 | 37.2 | 54.5 | 48.2 |

Round 3: the sprite memo also covers rows from the conversion cache
(`cache_epoch` invalidates it on any cache insert/reset; a replayed row
refreshes its entry's LRU stamp like the hit it replaces), object
coordinates through the slot pointer. Heavy scenes per pass (lines):
stage 2 ~320 (logic alone ~264: objects 122, sound ~55, SAT build 28,
player 26), stage 5's wall scene ~350 (objects 131, sprites 47), stage 7
~316 (objects 105). Each live object costs ~5,000-6,700 cycles per frame;
C-level changes are at diminishing returns.

**Full-rate logic** (`run_loop`): a pass that ends after the next VBlank
has gone by (and not inside it) owes the game a tick; the next tick runs at
once without waiting and skips the presentation (scroll, palette, sprites,
HUD; scene/shop changes, map streaming and the BAT queue still run), at
most `SS2_MAX_SKIP` (2) in a row. Game speed (logic ticks/s) and screen rate
(`ss2_present_n`/s), same route:

| | S1 | S2 | S3 | S4 | S5 | S6 | S7 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| before (game = screen) | 59.7 | 35.4 | 60.0 | 56.9 | 37.2 | 54.5 | 48.2 |
| game speed | 59.9 | 47.2 | 60.0 | 59.1 | 48.4 | 58.6 | 55.6 |
| screen | 59.5 | 21.2 | 60.0 | 56.7 | 25.3 | 53.4 | 44.5 |

Cap 1: S2/S5/S7 game 43.5/44.7/53.6, screen 26/29/46; cap 3: 49.3/49.7/56.4,
screen 17/23/44. Stages 2 and 5 cannot reach 60 this way: there the logic
alone takes more than a frame.

Hand-written 68000 tried (2026-10-24) on the hottest leaf, the terrain
probe (~20 calls a pass in stage 2): register arguments, table-built map
offset, checked against the C on 354,000 calls (`-D SS2_ASMCHECK`, 0
differences), yet no measurable gain (stage 2 objects 121 -> 123 lines):
GCC's inlined C is close to it, and the call plus the memory barrier it
imposes on callers cost the rest. Not kept. Reaching 60 in stage 2 would
need the object logic ~2x faster as a whole, not routine-level assembly;
the remaining levers are structural (e.g. running the logic at full rate
and skipping presentation when a frame is late, where the logic alone fits:
stage 7 ~250 lines, stage 2 ~264).

Round 2 (all output-identical: 62/62 traces, and a -D SS2_SPRCHECK build
that compares the memoized sprite table with the full path every pass):
object fields through a slot pointer (`OF(a)`, 128 functions),
`ss2_rom_byte` page by rotate, terrain probe inline with table-built map
offsets, per-entry sprite row memo, sat_banks maps once, spawn scan maps
bank 8 only after a spawn, two queued scroll transfers instead of four.

**RAM**: task stacks are 2 KiB each (deepest measured use 432 bytes,
`-D SS2_STACKCHK`); at 4 KiB only ~600 bytes of heap were left
(`-D SS2_HEAPCHK`), now 8.8 KiB. The PC-sampling build crashed at the old
size. Stages 2, 5 and 7 still have scenes over the frame budget.

Work per pass in the heavy stages is 300-350 lines against a 262-line
frame; objects (stage 2: 133 lines; terrain probes, `ss2_obj_common`,
`collide`), the SAT build + sprite conversion (45-100) and sound (~50) are
the remaining costs. Done so far, all output-identical: cache pair index,
SAT high-water mark and hoisted invariants in `draw_sprites`, per-pair
dirty table instead of `cell_dirty()` per row, cached FM frequency
division and attenuation. Scroll registers are now queued for the VBlank
with the sprite table and palette (they were written mid-screen: tearing,
and sprites a frame apart from the background).

## Status

| Subsystem | State |
| --- | --- |
| Level decode/render/stream | all 7 stages, verified on target (VRAM 764-1410 of 1488 static tiles) |
| Player `$C000` | exact (cloud, magic, push, $C4B8, $C4D7 pending) |
| Shots/magic `$D03D` (7 slots `$22E5`), cloud, revive/trap paths | exact on all shot traces (research/shots); drawn on target (shots = PCE sprite entries 7-13, cloud = entry 1; freeze flash and sweep via `$2201`) |
| Object engine, spawner, items, containers, score task, HUD bars | exact on traces |
| Enemies banks 5/7/9/$0F/$17/$1F + fixed 3/4 | exact on agent traces (see research/); boss calls `$6984` (message), `$6F40/$6F73` (defeat/drops), `$E1E2` task, `$F617` stage clear pending |
| Task scheduler | exact (per-frame, continuous, VBlank-bracketed) |
| Sprite sets `$774F/$77A5/$77D0`, staff art `$79F7` | RAM side exact (all 7 stage loads); cell sources recorded for a runtime sprite cache (renderer still uses the static census LUT) |
| Doors `$7DB5` | stage-1 round trip 289/299 exact (rest: redraw in-progress bytes); on target: fade out, redraw, fade in. Locked-door message `$BADE` pending |
| Fades `$71BA..$7297` | exact in door traces; target scales the Genesis palette by level |
| Sound | driver PSG-exact; YM via Z80 list |
| Dialogue window `$6984`/`$69EE` (boss speech) | exact on stage 2/3 boss traces; renders on target |
| HUD item icons `$BADE`, key items (kinds 10-14, 17, 26-28), stand-on items (kind 2) | ported |
| Townspeople, fortune teller, shops (item kind 29, bank 3 `$997F`-`$9E7A`, shop `$9E7B`-bank 4 `$A665`) | 31 tracer conversations exact (all 7 stages, every choice continuation, items given, money paid/lost); 7 shop visits (all 14 goods kinds, price rises, short money, owned goods) exact up to the exit, where `$7882`+`$EBE1` end at a VBlank boundary (source 8 or 9 VBlanks, native 3+5), replay then a frame behind; shop scene drawn on target (picture, prices, shopkeeper, icons, cursor) |
| Item kind 11 (`$81A6`) | wired to the shots system's `$D86A` |
| Pause magic select `$FE0C`, weapon box `$FE5A`, freeze flash `$EDB7`, sweep BG `$EDA0` | ported (shots traces m2 exact) |
| Power-on, title, attract demo, intro, new game, stage start (`src/ss2_flow.c`) | exact on power-on traces (`capture_boot.py`): title->Start->intro->stage 1 1672/1699, title->demo->title 7466/7499 (the rest: CPU-bound loads' in-progress bytes, map streamer `$8E`) |
| Genesis additions | Pad: START = RUN, C = SELECT, A = II (attack), B = I (jump); START+C (RUN+SELECT, the PCE reset) leaves to SELECT GAME. The UI names Genesis buttons only: "PUSH START BUTTON"; after START a GAME START / OPTIONS menu; OPTIONS has a music selector (`$00`-`$14`) and EXIT; the title does not roll into the demo while the menu is up; OPTIONS LANGUAGE (ENGLISH/JAPANESE) saved in cartridge SRAM at `$400` (`src/ss2_options.c`: "S2", version, language, check byte; SonSon's slots are `$000-$3FF`), verified across a headless power cycle (`SS2_SRAM=file.srm shot.py ...`). JAPANESE swaps in banks 1-2 of `arcade/Son Son II (Japan).pce` (`ss2_bank1_jp`/`ss2_bank2_jp`; the English patch rewrote only the text block, file `$36D6-$43D6`; same engine and font, kana at codes `$10-$7F`), verified on target with the continue messages |
| Stage clear (`$F617`: bonus tally, next stage) | injected trace (`capture_inject.py`, task 0 = `$F617`) 1087/1099 exact; on target: tally, score, stage 2 loads |
| Death `$F884`: game over (no charm), continue (charm `$22C1` bit 2: revive picture `$7ADE`/`$FBB1`, goddess messages, YES/NO) | injected traces: game over 494/499, continue 1085/1099 (the rest: `$71F4` palette step in progress, object-list order for a few frames after the stage restart); on target: both message chains, title return, revive into the stage |
| Ending (bank 4 `$AD5A`-`$B4D2`, bank 2 `$72DD`, `$7A9F`; `src/ss2_ending.c`) | exact on two 9000-pair traces (A: zenny tally, B: `$8A` set) 8992/9000 each; the rest are the `$77D0` load's and the `$EBE1` redraw's in-progress bytes. Renderer: `ss2_ending_part` (1 tally on the stage map, 2 picture, 3 credits), `ss2_scene = SS2_SCENE_ENDING` from `$7A9F`, zp `$6E` = `$88` from the picture on (top band scroll = camera), raster split at RCR `$E0` (band scroll `$51/$52`, `$54/$55`), credits font slide `ss2_end_font_dx`. On target (`-D SS2_DBG_STAGE=6 -D SS2_DBG_FLOW=4`): tally, picture with petals and dialogue, the picture's scroll, the Japanese epilogue band (32x64 plane; H-int at line 152 writes the band's VSRAM, the VBlank interrupt the picture's, both only while the main loop is off the VDP), credits pages with the sliding font, THE END. `$BAAF` clears `ss2_sat` and freezes `build_sat` until the next `$8732` (the credits show no sprites). The ending's sprites go through the run-time cache only (scene colour map): 64 more blocks (tiles 640-1151) in the RAM of the static tables' dirty bits, a pair index, and a per-SAT-slot memo |
| Cartridge | SELECT GAME -> SS2 -> START+C -> SELECT GAME -> SonSon ARCADE/HOME verified headless |
