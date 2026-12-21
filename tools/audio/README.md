# Audio di Yellow Star

Tutto l'audio e' sintetizzato offline da questi script (numpy, scipy,
soundfile: requirements-dev) e committato in `assets/audio/`; il gioco legge
solo i file e `assets/audio/manifest.json` tramite `src/audio.py`
(`AudioManager`).

## Comandi (dalla root del repo)

```bash
venv/Scripts/python.exe tools/audio/build_audio.py            # rigenera tutto (~4 min, brani in parallelo)
venv/Scripts/python.exe tools/audio/build_audio.py --only stage_a ui_move
venv/Scripts/python.exe tools/audio/build_audio.py --check    # rigenera in memoria e confronta col manifest
venv/Scripts/python.exe tools/audio/analyze.py [--png build/audio_analysis]
venv/Scripts/python.exe tools/audio/audition.py               # build/audio_preview.html
venv/Scripts/python.exe tools/audio/demos.py                  # tracce dimostrative del mixer
```

Una build completa toglie dal manifest e dal disco i file non piu' prodotti.

## Struttura

| File | Contenuto |
|---|---|
| `synth/` | oscillatori, filtri, effetti, batteria, partiture (`score.py`: lint, loop, stinger) |
| `content/theme.py` | il leitmotiv `THEME_HOOK` (battute 1-4 del title) |
| `content/music.py` | title e menu, mappa `TRACKS` di tutti i brani in loop |
| `content/soundtrack.py` | stage_a..d, boss, boss_final (S3) |
| `content/stingers.py` | boss_warning, stage_clear, game_over, victory, new_record |
| `content/sfx.py` | tutti gli effetti (mono .wav) |

Livelli: musica -18 dBFS RMS, effetti -13 dBFS e stinger -16 dBFS di
loudness a breve termine; i volumi relativi li danno i `SOUND_DEFS`.
Budget: `assets/audio` sotto 12 MB (test).

## Colonna sonora: scena -> brano

Le mappe sono anche in codice: `audio.MUSIC_BY_SCENE`, `audio.MUSIC_BY_BIOME`,
`audio.music_for_biome(nome)`.

| Scena / momento | Brano | Note |
|---|---|---|
| Title (attract mode compreso) | `title` | 100 BPM, La minore |
| Main menu, Options, Leaderboards, How to Play, Credits, AI Lab, Name Entry, Results | `menu` | stesso gruppo del title: `play_music("menu")` dissolve a tempo |
| Stage Mountain, Jungle | `stage_a` | 110.25 BPM, Do maggiore, outrun luminoso |
| Stage Sea, Arctic | `stage_b` | 108 BPM, Re dorico, arioso |
| Stage City, Desert | `stage_c` | 118.125 BPM, Mi minore armonico, scuro |
| Stage Space, finale, Endless nello spazio | `stage_d` | 126 BPM, La minore, il piu' denso |
| Endless | brano del bioma corrente (`music_for_biome`) | al cambio di bioma `play_music` dissolve in 1.2 s |
| Boss (incontri 1-7) | `boss` | 140 BPM, Re minore armonico |
| Boss finale (Eclipse) | `boss_final` | un tono sopra, strato extra |

Sequenze consigliate:
- **arrivo del boss**: `play("boss_warning")` (abbassa la musica per 2.6 s),
  poi `play_music("boss")` (o `boss_final`) quando il boss entra;
- **fine stage**: `stop_music(600)` e `play("stage_clear")`;
- **vittoria finale**: `stop_music(800)` e `play("victory")` (12 s);
- **game over**: `play("player_death")`, `stop("low_life_alarm")`, poi
  `play("game_over")` e `stop_music(1500)`;
- **nuovo record** (Results / Name Entry): `play("new_record")`.

Gli stinger usano un canale dedicato, uno alla volta (`audio.STINGERS`).

## Eventi del World -> effetti

Eventi esistenti (`world.events`, tuple `(tipo, x, y, nave, dati)`): `x`
va passato a `play(..., x=x)` per il pan. `nave == human` e' la nave del
giocatore, le altre sono l'alleato AI in coop.

| Evento del World | Condizione | Suono |
|---|---|---|
| `shot_fired` | nave del giocatore | `shoot_t{data['tier']}` |
| `shot_fired` | nave alleata | `ally_shoot` |
| `missile_fired` | giocatore / alleata | `missile` / `ally_missile` |
| `enemy_killed` | `cause == 'bullet'` | `explosion_s` (Drone, Weaver, Diver, Charger, Gunner), `explosion_m` (elite), `explosion_l` (Bulwark) |
| `enemy_killed` | `cause == 'missile'` | `missile_hit` + l'esplosione della taglia |
| `enemy_killed` | `cause == 'bomb'` | niente (copre `bomb`) |
| `enemy_killed` | speronamento | il colpo subito (`player_hit` / `shield_hit`) |
| `asteroid_hit` | colpo non letale | `enemy_hit` |
| `asteroid_destroyed` | | `asteroid_break` |
| `pickup_collected` | `data['ptype']` | `pickup_engine`, `pickup_weapon`, `pickup_shield`, `pickup_bomb`, `pickup_missile` |
| `bomb_used` | | `bomb` |
| `level_up` | | `level_up` |
| `shield_hit` / `shield_break` | nave del giocatore | `shield_hit` / `shield_break` |
| `ship_hit` | giocatore, `lives > 1` | `player_hit` |
| `ship_hit` | giocatore, `lives == 1` | `player_hit` e `play("low_life_alarm")`: due bip ogni 1.6 s per 8 s, poi tace da solo (`loop_count`); non va riarmato a tempo |
| vita extra / ricarica scudo | giocatore | `stop("low_life_alarm")` se le vite tornano > 1 |
| `ship_eliminated` | nave alleata | `ally_down` |
| `game_over` | | `stop("low_life_alarm")`, `player_death`, poi lo stinger `game_over` |

Eventi da aggiungere col nucleo di M3/M6 (nomi suggeriti):

| Evento futuro | Suono |
|---|---|
| sparo nemico (`enemy_shot`) | `enemy_shoot` (tenue, 3 varianti, max 4 voci) |
| colpo non letale su nemico con HP (`enemy_damaged`) | `enemy_hit` |
| carica / mira nemica, telegraph del boss (>= 0.5 s) | `telegraph` all'inizio del telegraph |
| colpo sul boss (`boss_damaged`) | `boss_hit` |
| cambio di fase (`boss_phase`) | `boss_phase` |
| morte del boss (`boss_killed`) | `boss_death`, poi `stage_clear` |
| vita extra (`extra_life`) | `extra_life` |
| scudo ricaricato (`shield_recharged`) | `shield_recharge` |

## Interfaccia -> effetti

I suoni con `SoundDef.ui` suonano anche col gioco in pausa.

| Azione | Suono |
|---|---|
| cursore su/giu', cambio di tab o di valore | `ui_move` |
| conferma, avvio | `ui_accept` |
| indietro, chiusura | `ui_back` |
| azione non permessa | `ui_error` |
| apertura pausa (dopo `pause()`) | `pause_in` |
| chiusura pausa (prima o dopo `resume()`) | `pause_out` |
| lettera nell'inserimento nome | `name_key` |
| conteggio del punteggio nei Results | `score_tick` (al massimo uno ogni 35 ms) |

## Mix

`SOUND_DEFS` (in `src/audio.py`) fissa volume, istanze, intervallo minimo,
priorita' (canali riservati), famiglia (attenuazione delle raffiche) e
ducking della musica. Il margine `MIX_HEADROOM_DB` tiene sotto -1 dBFS i
casi peggiori di `demos.render_stress` e `demos.render_stress_s3`
(`test_dense_mix_headroom`, `test_dense_mix_headroom_s3`).
