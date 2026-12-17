# Changelog

## 1.7.5
- **Satisfying Balls: an idea that is a simulation's name always gets that simulation**, however it is typed (capitals, extra spaces, bullets, numbers, quotes, trailing full stops, Windows line breaks, a plural). An idea with no matching name says so clearly and the batch carries on with the others.
- Math & Puzzles: when no built-in puzzle fits, the queue now says why (AI turned off, AI not available, or the AI answer failed its check).
- Local AI (Ollama): every call is capped at 2 minutes; after the first failure the rest of the batch skips the AI at once.
- A failed job card now shows which app version made it, and the header warns if a newer version is installed but the app was not restarted (an old copy still running was why 1.7.4 fixes did not show).

## 1.7.4
- **A failed video no longer stops the batch.** The rest keep going and the job ends with "N made, M failed: reason".
- Job cards now show the real error first ("Type: message"), plus real progress, time elapsed, time left and last activity.
- An idea you typed is used exactly; it is never swapped for a similar one.
- Stuck video encoder: after 5 minutes with no progress the app retries once, then skips that video and carries on.
- The computer stays awake while videos are being made. Closing the laptop lid still sleeps it - the app warns you.
- The queue is saved: after a crash, restart or sleep, **Resume remaining** offers to continue the unfinished jobs.
- Local AI (Ollama) no longer hangs the app: quick availability check, then it is skipped after 5 minutes.

## 1.7.3
- **Fixed: several ideas gave videos with the same headline.** Each idea now gets its own video, and the queue shows what every idea was turned into.
- Pasting a list into "Several ideas at once" makes one row per line; commas in one box mean one idea per video.
- Limits: only Story (and Math with your AI model) writes about any idea. The other styles use built-in content, so an idea they have nothing for gets a different video, and the queue says so. Interview Questions ignores idea text.

## 1.7.2
- **Fixed: videos failing with "Broken pipe".** If the video encoder stops, Math & Puzzles and the other narrated videos now try once more with lighter settings.
- If a video still fails, the message now says why, and details are saved in `ffmpeg_error.log` in the app folder (send that file if you need help).
- The app now warns you before starting if there is less than 1 GB of free disk space.

## 1.7.1
- **Library: Delete all videos** - one button removes every video and its cover image. It asks first and shows how many and how big.
- Each video in the Library also has its own trash button.
- Deleted videos go to the Windows Recycle Bin, so you can restore them. Deleting waits until no video is being made.
- Fixed: a new video no longer takes the file name of one you already published and then deleted.

## 1.7.0
- **All the video styles look and sound much better** (same cards, same options): themed animated backgrounds, glow, finale moments, richer sound and steady, even loudness.
- **Satisfying Balls**: every simulation has the new look, ball trails, shockwaves and layered sound.
- **Country Battle**: 4 arenas, bigger glossy flags with health rings, knock-out feed, countries-left counter, final duel zoom and a winner show.
- **Music Balls**: 11 different instrument stages, so videos no longer look alike. Fixed: Brick Rain failing on Yankee Doodle.
- **Piano Balls**: 15 piano designs instead of one.
- **Music and Piano**: 60 public-domain songs (was 23).
- **Rays**: new glass and light effects, 24 vessel shapes, a finale.
- The app takes turns between songs, looks and arenas instead of repeating them.
- Videos take about 2 to 3 times longer to make than before.

## 1.6.0
- New style: **Rays** - rays of light bounce inside a glass vessel (1, then 10, then 100 rays), 16 vessel shapes, new colours and counts every time.
- New style: **Country Battle** - flag balls shoot it out until one country is left (World, Asia, Southeast Asia, Football line-ups).
- New style: **Piano Balls** - guess the song: every note is a ball that lands on its piano key on the beat (23 public-domain songs).
- New style: **Interview Questions** - 300 famous interview puzzles solved step by step with a voice-over; a question is never made twice.
- Story & Facts: one-click series - **Atomic Habits**, **Tech Disasters**, **Decision Bias** (real stories, ready-made topic lists).
- Fonts are loaded from memory, so updates can always replace every file.

## 1.5.3
- Update button is sturdier: retries the download, skips files that are locked instead of failing, and shows the real reason if it cannot update.

## 1.5.2
- New: **never the same video twice** - the app remembers every puzzle, script, simulation and song it has made (data/history.json) and only makes new ones; if the AI repeats itself the script is rewritten from a new angle.
- New: **different look every time** - colour theme default is now "Different every time": every video gets its own palette, background pattern, panel shape and header layout.
- 230 different template puzzles (10 per type), spread across types so a batch is varied.

## 1.5.1
- Fix: "Several ideas at once" with AI problems no longer makes fewer reels than asked - failed AI answers are retried more and topped up with template problems.
- More problem variants (10 per template), temp files are per-process so parallel renders cannot clash, safer voice/scene handling.

## 1.5.0
- New: **Several ideas at once** - add a list of ideas, pick a style for each and choose how many reels to make per idea.
- New: **YouTube scheduling** (Publish > YouTube) with a full step-by-step guide. Upload as Private in Studio, the app sets title, description and time (same times as Facebook/Instagram).

## 1.4.2
- Queue no longer blinks: cards update in place.
- Satisfying Balls from a reference: the simulation is chosen to match what the reference is about (name, hashtags, description), not at random.

## 1.4.1
- Updating no longer leaves the app closed: the app restarts itself reliably (waits for the port, no extra browser tab) and the page reloads on its own.

## 1.4.0
- Reference links: after the analysis the app starts making the closest video by itself (no questions). Options to make more or change the style are tucked away below. The music scene is chosen from what the reference is about.

## 1.3.5
- Update check uses GitHub's API so a new version shows up immediately (the raw link could lag by minutes).

## 1.3.4
- Updates: always asks GitHub for the newest version (no stale cache, checks every 10 minutes), shows the version you have and the latest, shows errors, and adds an Update now button in Settings.

## 1.3.3
- Guide: full step-by-step VPS checklist (Windows and Linux): connect, install Python, copy the files, token check, start-on-boot, what to expect, fixes. The VPS package README matches.

## 1.3.2
- Runs without the black console window (start_hidden.vbs / pythonw), no flashing windows from ffmpeg, single instance, Quit button and desktop-shortcut button in Settings.
- Reference links: analysis can no longer return placeholder text; reference colours, pace and length shape all styles.
- Cleaner update banner text.

## 1.3.0
- New Guide page: step-by-step instructions for beginners (first video, AI, Instagram token, Facebook token, GitHub hosting, scheduling, VPS, troubleshooting).
- Publish page: "How do I get this?" links next to each field, and a "Make my Facebook token permanent" button (no script needed).
- Create page: "New here?" hint that opens the guide.

## 1.2.0
- New Publish page: schedule videos on a Facebook Page (native scheduling), host them for Instagram, build a mixed Math/ASMR/Music/Story plan, download a ready VPS package, and check that everything matches.

## 1.1.1
- Math scenes: fixed a crash in the round-trip scene and symbols in subtitles.

## 1.1.0
- Math videos are now illustrated: every problem draws its own animated scene (cars on a road, a lake filling with lily pads, a clock showing the real time, N people shaking hands, doors, trains and a fly, a stack of logs ...) built from the problem's own numbers.
- Fixed a wrong explanation in the coupon-order puzzle (percent off first is the cheaper order).

## 1.0.3
- One-command Windows installer (install.ps1); picks Python 3.11/3.12 automatically; setup no longer fails on Python 3.14+.

## 1.0.2
- Video layout rebuilt: framed stage, centred content, big working-out line, merged equations (3 x 9 = 27), no missing symbols.
- Library thumbnails and previews fixed for titles containing #.

## 1.0.1
- README screenshots; deep links to pages inside the app.

## 1.0.0
- First release: Math & Puzzles, Satisfying Balls, Music Balls, Story & Facts, reference-link imitation, library, settings and auto-update.
