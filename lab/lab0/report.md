# Лабораторная работа 0

## Промпт

```text
You are a senior game developer and UI designer. Build a complete, polished, production-quality Tetris game in a SINGLE self-contained file: index.html (HTML + CSS + vanilla JavaScript, no frameworks, no external libraries, no external assets, no CDN). It must run by simply opening the file in a modern browser.

This is a one-shot task: deliver the full, working code in one response. No placeholders, no TODOs, no "implement this yourself", no pseudo-code. Before the code, write nothing except one short line. After the code, write a brief list of controls and features.

## Core gameplay (follow the Tetris Guideline)
- 10x20 visible playfield plus 2 hidden rows above it for spawning.
- 7 tetrominoes (I, O, T, S, Z, J, L) with standard colors and standard spawn positions/orientations.
- 7-bag randomizer.
- Super Rotation System (SRS) with the full wall kick tables (separate table for the I piece). Rotate clockwise and counter-clockwise, plus 180° rotation as a bonus key.
- Hold piece (once per piece drop), Next queue showing the next 5 pieces.
- Ghost piece showing where the piece will land.
- Soft drop, hard drop (instant lock).
- Lock delay of 500 ms with move reset (max 15 resets per piece) so the piece does not lock instantly on touching the floor.
- DAS/ARR: delayed auto shift and auto repeat rate for left/right movement, implemented manually via a fixed-timestep game loop (do not rely on browser key repeat).
- Gravity speed curve by level (use the guideline formula or a close table), level up every 10 lines. Start level selectable.
- Scoring: single/double/triple/tetris, soft drop and hard drop points, combo, back-to-back bonus for Tetris and T-spins, T-spin detection (3-corner rule, including mini), perfect clear bonus. Show a floating label for special clears ("TETRIS", "T-SPIN DOUBLE", "BACK-TO-BACK", "COMBO x3", "PERFECT CLEAR").
- Game over when a piece cannot spawn. Restart with one key.
- Pause with P or Esc, with the board hidden or blurred while paused (no cheating by pausing).

## Game modes
- Marathon (endless with levels).
- Sprint (clear 40 lines as fast as possible, show a timer and final time).
- Ultra (score as much as possible in 2 minutes).
Mode selection on a start screen.

## Visual design (this is what makes it look "wow")
- Modern, cohesive dark theme with neon/glass aesthetics, a subtle animated background (e.g. slowly drifting gradient or starfield on canvas), and a clean, readable layout: Hold on the left, board in the center, Next queue and stats on the right.
- Render the game on <canvas> with crisp rendering on high-DPI screens (handle devicePixelRatio).
- Blocks with depth: gradients, inner highlight, subtle glow. Ghost piece as an outline.
- Smooth animations: line clear animation (flash, then collapse), hard drop trail, piece lock flash, screen shake on hard drop and Tetris, particle effects on line clears (scaled with the number of lines), level-up effect.
- Smooth piece movement rendering (interpolation is a bonus, but correctness comes first).
- Responsive layout: scales to any window size, keeps the board aspect ratio, works on mobile.
- Typography: use a system font stack, tabular numbers for score and time.

## Audio
- Procedural sound effects and a simple looping background track generated with the Web Audio API (no audio files): move, rotate, lock, hard drop, line clear (different for 1-4 lines), T-spin, level up, game over.
- Audio starts only after the first user interaction. Mute button and volume sliders for music and effects.

## UX and extras
- Start screen, pause screen, game over screen with stats (score, lines, level, time, pieces per second, max combo).
- High scores per mode saved in localStorage (wrap every storage access in try/catch and fall back to in-memory storage).
- Settings panel: DAS, ARR, soft drop speed, ghost on/off, grid on/off, rotate keys, volume, and a toggle for reduced motion. Settings persist.
- Rebindable keys is a bonus; default controls: Left/Right arrows move, Down soft drop, Space hard drop, Up or X rotate CW, Z rotate CCW, A rotate 180°, C or Shift hold, P or Esc pause, R restart.
- Touch controls for mobile: swipe left/right to move, swipe down to soft drop, swipe up or tap for rotate, a hold button, and a hard drop button. Show them only on touch devices.
- Gamepad support via the Gamepad API is a bonus.

## Code quality requirements
- Clean, well-structured code in clearly separated sections: constants, piece data and SRS tables, game state/logic (pure, separated from rendering), input handling, renderer, audio, UI/screens, main loop.
- Fixed timestep update loop (60 Hz) with requestAnimationFrame rendering; no logic tied to frame rate.
- No global-state spaghetti: use classes or modules inside the file. Short comments only where logic is non-obvious (SRS kicks, T-spin detection, lock delay).
- Handle edge cases: window blur auto-pauses, key held while pause/unpause, simultaneous keys, tab visibility change, rapid restarts without duplicated loops or event listeners.

## Self-check before answering
Mentally verify: all 7 pieces rotate correctly in all 4 states with kicks; I piece kicks use the I table; T-spin detection works; lock delay resets work and are capped; line clear handles 1-4 lines and multiple rows correctly; hold cannot be used twice in a row; game over triggers correctly; no console errors; nothing depends on external resources.

Output the complete index.html in a single code block.
```

## Адреса опубликованных приложений

- **App 1 (Gemini):** [https://tetris-aidev-course.ai.studio](https://tetris-aidev-course.ai.studio)
- **App 2 (Qwen):** [https://chat.qwen.ai/s/deploy/t_785d8873-3331-45ec-b64c-5d9811371399](https://chat.qwen.ai/s/deploy/t_785d8873-3331-45ec-b64c-5d9811371399)

> ⚠️ Ссылки могут быть недоступны, так как неизвестно, какие лимиты установлены у Google AI Studio и Qwen на хостинг опубликованных приложений.

## Сравнение и впечатления

У Google AI Studio результат получился намного лучше — и по визуалу, и по функционалу. Gemini выдал рабочий Тетрис буквально за пару минут, всё красиво, всё работает, таймер нормальный, статистика вся на месте. У Qwen тоже что-то получилось, но сразу видно разницу: таймер сломан (показывает какие-то -29849626:-6), очередь фигур только 3 вместо 5, на экране Game Over доска не очищается. В общем, сыроватое.

VibeCraft я не использовал, потому что там моделька глючит — не хочет писать код, вечно застревает на этапе планирования, думает и думает, только токены кушает. Как платформа VibeCraft вообще ужасная, честно говоря.

Если выбирать, я бы выбрал AI Studio. Там модели посильнее, работает быстро, результат сразу нормальный. Нет смысла сидеть на чём-то хуже, когда есть Gemini.

## Скриншоты

### App 1 (Gemini)

#### Стартовый экран — выбор режима игры
![Стартовый экран — выбор режима (Marathon / Sprint 40L / Ultra 2M)](images/app1_start_screen.png)

#### Игровой процесс
![Игровой процесс — неоновый дизайн, очередь из 5 фигур, счёт, уровень и таймер](images/app1_gameplay.png)

#### Настройки
![Панель настроек — громкость SFX/музыки, DAS, ARR, ghost piece, reduced motion](images/app1_settings.png)

#### Экран Game Over
![Экран окончания игры — финальный счёт, линии, время, макс. комбо, скорость фигур](images/app1_game_over.png)

### App 2 (Qwen)

#### Стартовый экран — выбор режима игры
![Стартовый экран — «Neon Tetris», выбор режима (Marathon / Sprint 40L / Ultra 2M), кнопка Settings](images/app2_start_screen.png)

#### Игровой процесс
![Игровой процесс — очередь из 3 фигур, баг с таймером (отрицательное значение -29849626:-6)](images/app2_gameplay.png)

#### Настройки
![Панель настроек — DAS Delay, ARR Rate, Ghost Piece, Grid Lines, Volume](images/app2_settings.png)

#### Экран Game Over
![Экран окончания игры — финальный счёт 250, 0 линий, сломанный таймер, доска не очищена](images/app2_game_over.png)

