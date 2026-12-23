"""Tutte le stringhe dell'interfaccia (in inglese, ASCII: font bitmap 32-126).

Le scene e i widget non scrivono testi a schermo propri: li prendono da qui
(eccezione: numeri, nomi dei giocatori e glifi dei tasti). Il test
`tests/test_ui.py` controlla che nessuna stringa di questo modulo, e nessun
testo disegnato durante il giro del grafo delle scene, contenga italiano.
"""

GAME_TITLE = "YELLOW STAR"

# ── Comuni ──
BACK = "BACK"
SELECT = "SELECT"
CONFIRM = "CONFIRM"
CANCEL = "CANCEL"
YES = "YES"
NO = "NO"
ON = "ON"
OFF = "OFF"
ADJUST = "ADJUST"
TABS = "TABS"
CHANGE = "CHANGE"
COMING_SOON = "Coming soon"
RESERVED = "Reserved"
GLYPH_ARROWS = "ARROWS"
GLYPH_DPAD = "D-PAD"

# ── Title ──
PRESS_START = "PRESS START"
TITLE_TAGLINE = "A NEON SHOOTER THAT LEARNS FROM YOU"
TITLE_FULLSCREEN = "F11  FULLSCREEN"
TITLE_FOOTER = "(C) 2026 YELLOW STAR  -  MIT LICENSE"
DEMO_PLAY = "DEMO PLAY"
DEMO_HINT = "PRESS START"

# ── Main menu ──
MENU_CAMPAIGN = "CAMPAIGN"
MENU_ENDLESS = "ENDLESS"
MENU_AI_LAB = "AI LAB"
MENU_LEADERBOARDS = "LEADERBOARDS"
MENU_OPTIONS = "OPTIONS"
MENU_HOW_TO_PLAY = "HOW TO PLAY"
MENU_CREDITS = "CREDITS"
MENU_QUIT = "QUIT"
MENU_DESC = {
    "campaign": "Seven stages, eight boss fights and an ending",
    "endless": "Survive as long as you can and chase the high score",
    "ai_lab": "Train the neural network, watch it play, fly with it",
    "leaderboards": "Local high scores by mode and difficulty",
    "options": "Audio, video, controls and data",
    "how_to_play": "Controls, pickups, enemies and bosses",
    "credits": "Who made this",
    "quit": "Back to the desktop",
}
QUIT_TITLE = "QUIT GAME?"
QUIT_MESSAGE = "Close Yellow Star and return to the desktop."

# ── Endless setup ──
SETUP_TITLE = "ENDLESS"
SETUP_PLAYERS = "PLAYERS"
SETUP_SOLO = "SOLO"
SETUP_COOP = "CO-OP WITH AI"
SETUP_DIFFICULTY = "DIFFICULTY"
SETUP_START = "START"
DIFFICULTY_LABELS = {"easy": "EASY", "normal": "NORMAL", "hard": "HARD"}
SETUP_DIFFICULTY_NOTE = "Easy and Hard rules are coming soon: every run uses Normal for now"
SETUP_SOLO_DESC = "Just you. Your runs can teach the AI (see Options)"
SETUP_COOP_DESC = "You and the trained AI share one world and one score"
COOP_NO_GENOME = "Train the AI first: no trained genome yet"
COOP_BAD_GENOME = "The saved genome does not match this version"

# ── Gameplay ──
HUD_SCORE = "SCORE"
HUD_HI = "HI"
# Nell'Endless il "livello" e' il rank del director (sale a tempo)
HUD_LEVEL = "RANK"
HUD_RANK = "RANK"
HUD_AI = "AI"
HUD_REC = "REC"
HUD_LAST_LIFE = "LAST LIFE"
HUD_DEMO = "AI DEMO"
HUD_ALLY_DOWN = "ALLY DOWN"
HUD_NO_GENOME = "NO COMPATIBLE AI GENOME - PLAYING SOLO"
HUD_LEVEL_UP = "RANK {level}!"
HUD_PICKUP = "+{name} LV.{level}"
HUD_MISSILES = "MSL"
HUD_BOMBS = "BMB"
GAME_OVER = "GAME OVER"
POWERUP_NAMES = {"engine": "ENGINE", "weapon": "WEAPON", "shield": "SHIELD", "bomb": "BOMB"}
UPGRADE_SHORT = {"engine": "ENG", "weapon": "WPN", "shield": "SHD", "bomb": "BMB"}

# ── Pause ──
PAUSE_TITLE = "PAUSED"
PAUSE_RESUME = "RESUME"
PAUSE_RESTART = "RESTART"
PAUSE_OPTIONS = "OPTIONS"
PAUSE_HOW_TO_PLAY = "HOW TO PLAY"
PAUSE_QUIT = "QUIT TO MENU"
RESTART_TITLE = "RESTART RUN?"
RESTART_MESSAGE = "The current run ends and its score is lost."
QUIT_RUN_TITLE = "QUIT TO MENU?"
QUIT_RUN_MESSAGE = "The current run ends and its score is lost."

# ── Results / name entry / leaderboard ──
RESULTS_TITLE = "RESULTS"
RESULTS_SCORE = "SCORE"
RESULTS_LEVEL = "RANK"           # Endless: il rank del director, come nell'HUD
RESULTS_TIME = "TIME"
RESULTS_KILLS = "KILLS"
RESULTS_ACCURACY = "ACCURACY"
RESULTS_LIVES = "LIVES LOST"
RESULTS_MODE = "MODE"
RESULTS_NEW_RECORD = "NEW HIGH SCORE!"
RESULTS_TOP10 = "YOU MADE THE TOP 10"
RESULTS_CONTINUE = "CONTINUE"
NAME_TITLE = "ENTER YOUR NAME"
NAME_OK = "OK"
NAME_HELP_PAD = "UP/DOWN LETTER   LEFT/RIGHT MOVE"
NAME_HELP_KEYS = "TYPE YOUR NAME OR USE THE ARROWS"
NAME_DISCARD_TITLE = "DISCARD SCORE?"
NAME_DISCARD_MESSAGE = "Your score will not be saved."
LEADERBOARD_TITLE = "LEADERBOARD"
LEADERBOARD_RANK = "#"
LEADERBOARD_NAME = "NAME"
LEADERBOARD_SCORE = "SCORE"
LEADERBOARD_EMPTY = "No scores yet. Be the first!"
LEADERBOARD_YOUR_SCORE = "YOUR SCORE {score}"
PLAY_AGAIN = "PLAY AGAIN"
MAIN_MENU = "MAIN MENU"
MODE_LABELS = {"solo": "SOLO", "coop": "CO-OP", "campaign": "CAMPAIGN"}
LEADERBOARDS_HELP = "LEFT/RIGHT DIFFICULTY   UP/DOWN MODE"
RESULTS_STAGE = "STAGE"
RESULTS_STAGE_VALUE = "{n} {name}"

# ── Campaign ──
HUD_STAGE = "STAGE"
HUD_ENRAGED = "ENRAGED"
BOSS_WARNING = "WARNING"
STAGE_CLEAR_BANNER = "STAGE CLEAR"
CAMPAIGN_TITLE = "CAMPAIGN"
CAMPAIGN_DIFFICULTY = "DIFFICULTY"
CAMPAIGN_STAGE = "STAGE {n}"
CAMPAIGN_LOCKED = "Clear stage {n} to unlock it"
CAMPAIGN_BEST = "BEST {score}"
CAMPAIGN_NOT_CLEARED = "-"
CAMPAIGN_CLEARED = "CAMPAIGN CLEARED ON {difficulty}"
CAMPAIGN_HINT = "3 continues per run. A continue resets your score to zero."
CAMPAIGN_STAGE_DESC = "{tagline}  -  BOSS: {boss}"
CAMPAIGN_START_DESC = "Start from stage {n}"
STAGE_INTRO_TOP = "STAGE {n} OF {total}"
STAGE_INTRO_BOSS = "TARGET: {boss}"
STAGE_INTRO_READY = "GET READY"
STAGE_INTRO_SKIP = "SKIP"
STAGE_CLEAR_TITLE = "STAGE {n} CLEAR"
CLEAR_SCORE = "SCORE"
CLEAR_BONUS = "CLEAR BONUS"
CLEAR_NO_MISS = "NO MISS"
CLEAR_NO_MISS_YES = "PERFECT"
CLEAR_NO_MISS_NO = "-"
CLEAR_TIME = "TIME"
CLEAR_KILLS = "KILLS"
CLEAR_BOSS = "BOSS"
CLEAR_BOSS_DOWN = "DESTROYED"
CLEAR_BOSS_ESCAPED = "ESCAPED"
CLEAR_NEW_BEST = "NEW STAGE BEST!"
CLEAR_UNLOCKED = "STAGE {n} UNLOCKED"
CLEAR_NEXT = "NEXT STAGE"
CLEAR_FINISH = "CONTINUE"
CONTINUE_TITLE = "CONTINUE?"
CONTINUE_LEFT = "{n} CONTINUES LEFT"
CONTINUE_LAST = "LAST CONTINUE"
CONTINUE_YES = "CONTINUE"
CONTINUE_NO = "GIVE UP"
CONTINUE_NOTE = "Your score resets to zero"
CONTINUE_FROM_BOSS = "You restart just before the boss"
CONTINUE_FROM_START = "You restart from the beginning of the stage"
VICTORY_TITLE = "MISSION COMPLETE"
VICTORY_LINES = (
    "The Eclipse goes dark and the swarm falls silent.",
    "Seven skies are clear again.",
    "",
    "Thank you for flying Yellow Star.",
)
VICTORY_SCORE = "FINAL SCORE"
VICTORY_CONTINUES = "CONTINUES USED {n}"
VICTORY_CONTINUE = "CONTINUE"
RESTART_STAGE_TITLE = "RESTART STAGE?"
RESTART_STAGE_MESSAGE = "The stage starts again from your last checkpoint."
# Nomi a schermo di stage e boss (src/content/stages.py e bosses.py)
STAGE_NAMES = {
    "mountain": "MOUNTAIN PASS",
    "sea": "OPEN SEA",
    "jungle": "DEEP JUNGLE",
    "desert": "DUNE SEA",
    "arctic": "FROZEN SHELF",
    "city": "NEON CITY",
    "space": "ECLIPSE",
}
STAGE_TAGLINES = {
    "mountain": "Break through the ridge patrol",
    "sea": "The carrier fleet holds the strait",
    "jungle": "Something long moves under the canopy",
    "desert": "A fortress buried in the sand",
    "arctic": "The heron returns, colder",
    "city": "The sky fortress over the towers",
    "space": "Beyond the sky, the source of the swarm",
}
BOSS_NAMES = {
    "heron": "HERON FRIGATE",
    "leviathan": "LEVIATHAN",
    "mamba": "MAMBA",
    "bastion": "BASTION",
    "glacier": "GLACIER FRIGATE",
    "skyhold": "SKYHOLD",
    "hydra": "HYDRA",
    "eclipse": "ECLIPSE",
}

# ── Options ──
OPTIONS_TITLE = "OPTIONS"
TAB_AUDIO = "AUDIO"
TAB_VIDEO = "VIDEO"
TAB_CONTROLS = "CONTROLS"
TAB_GAMEPLAY = "GAMEPLAY"
TAB_DATA = "DATA"
OPT_MASTER = "MASTER VOLUME"
OPT_MUSIC = "MUSIC VOLUME"
OPT_SFX = "EFFECTS VOLUME"
OPT_FULLSCREEN = "FULLSCREEN"
OPT_SCALE = "WINDOW SCALE"
OPT_SCALE_AUTO = "AUTO"
OPT_VSYNC = "VSYNC"
OPT_VSYNC_NOTE = "Applies after a restart"
OPT_SHAKE = "SCREEN SHAKE"
OPT_REDUCED_FLASHES = "REDUCED FLASHES"
OPT_HIGH_CONTRAST = "HIGH CONTRAST"
OPT_HIGH_CONTRAST_DESC = "Solid HUD panels, dimmed background, outlined ships and shots"
OPT_BLOOM = "BLOOM"
OPT_RECORD = "RECORD MY RUNS FOR THE AI"
OPT_RECORD_DESC = "Solo runs are saved so the AI can learn from your moves"
OPT_RESET_SCORES = "RESET LEADERBOARDS"
OPT_RESET_SETTINGS = "RESET ALL SETTINGS"
OPT_RESET_BINDINGS = "RESET CONTROLS TO DEFAULT"
RESET_SCORES_TITLE = "RESET LEADERBOARDS?"
RESET_SCORES_MESSAGE = "Every local high score is deleted. This cannot be undone."
RESET_SETTINGS_TITLE = "RESET ALL SETTINGS?"
RESET_SETTINGS_MESSAGE = "Audio, video, controls and gameplay go back to default."
SCORES_RESET_DONE = "Leaderboards cleared"
SETTINGS_RESET_DONE = "Settings restored"
BINDINGS_RESET_DONE = "Controls restored"
CONTROLS_KEYBOARD = "KEYBOARD"
CONTROLS_GAMEPAD = "GAMEPAD"
CONTROLS_PRESS_KEY = "PRESS A KEY  (ESC CANCELS)"
CONTROLS_PRESS_BUTTON = "PRESS A BUTTON  (ESC CANCELS)"
CONTROLS_STICK = "STICK / D-PAD"
CONTROLS_STICK_SHORT = "STICK"
CONTROLS_SWAPPED = "Swapped with {other}"
CONTROLS_RESERVED_KEY = "That key is reserved for the menus"
CONTROLS_RESERVED_BUTTON = "That button is reserved"
CONTROLS_NOTE = "ESC always pauses and the menus always use arrows, ENTER and ESC"
ACTION_LABELS = {
    "move_up": "MOVE UP",
    "move_down": "MOVE DOWN",
    "move_left": "MOVE LEFT",
    "move_right": "MOVE RIGHT",
    "fire": "FIRE",
    "missile": "MISSILE",
    "bomb": "BOMB",
    "pause": "PAUSE",
}
DATA_SCORES_INFO = "Leaderboards: {count} scores saved"
DATA_PATH_INFO = "Data folder: {path}"

# ── How to play ──
# I numeri tra graffe li mette src/scenes/info.py `howto_facts()`, che li legge
# dalle costanti del gioco: non vanno scritti qui.
HOWTO_TITLE = "HOW TO PLAY"
HOWTO_TABS = ("BASICS", "PICKUPS", "THREATS", "BOSSES")
HOWTO_NEXT = "NEXT PAGE"
HOWTO_DONE = "DONE"
HOWTO_PAGES = "PAGES"
HOWTO_CONTROLS = "CONTROLS"
HOWTO_KEYBOARD = "KEYBOARD"
HOWTO_GAMEPAD = "GAMEPAD"
HOWTO_MOVE = "MOVE"
HOWTO_FIRE = "FIRE (HOLD)"
HOWTO_MISSILE = "MISSILE"
HOWTO_BOMB = "BOMB"
HOWTO_PAUSE = "PAUSE"
HOWTO_ALIVE = "STAYING ALIVE"
HOWTO_ALIVE_LINES = (
    "You start with {lives_easy} lives on Easy, {lives_normal} on Normal and {lives_hard} on Hard.",
    "A hit costs one life. If your shield is up, it costs one shield point instead.",
    "After a hit your ship blinks: nothing can hurt you for about {safe_s} seconds.",
    "Losing a life clears the enemy shots, but your weapon drops one level (not on Easy).",
    "On Easy, a hit that would cost a life sets off one of your bombs instead.",
    "Extra lives come at {life_1} and {life_2} points, then every {life_step}. "
    "You can hold {lives_cap}.",
)
HOWTO_UPGRADES = "UPGRADES"
HOWTO_PICKUP_TEXT = {
    "pickup_weapon": ("WEAPON", "More shots, faster fire"),
    "pickup_engine": ("ENGINE", "A faster ship"),
    "pickup_shield": ("SHIELD", "+1 shield; higher levels hold {shield_max}"),
    "pickup_bomb": ("BOMB", "+1 bomb; higher levels hold {bombs_max}"),
    "pickup_missile": ("MISSILE", "+1 missile, up to {missiles_max}"),
}
HOWTO_UPGRADE_LINES = (
    "Shot-down enemies drop them, at least one every {pity} kills. Missiles float in every "
    "{missile_s} seconds.",
    "Upgrades stop at level {cap}. In Campaign the weapon limit rises with the stages, "
    "up to {weapon_cap}.",
    "A pickup past its limit gives you points.",
)
HOWTO_WEAPONS = "YOUR WEAPONS"
HOWTO_WEAPON_TEXT = (
    ("GUN", "{shots_max} shots at once at level {cap}. In Campaign, level {wings_level} adds "
            "diagonal shots and level {plasma_level} adds stronger plasma."),
    ("MISSILE", "Curves towards enemies ahead and flies through them: {missile_dmg} damage "
                "in all. It ignores asteroids."),
    ("BOMB", "Clears enemies, enemy shots and asteroids. Level {freeze_level} also delays new "
             "enemies, level {double_level} doubles its points, level {field_level} shields you "
             "for {field_s} seconds."),
)
HOWTO_WARNINGS = "READ THE WARNINGS"
HOWTO_WARNING_LINES = (
    "A red dashed line means an aimed shot or a charge is coming. Get off the line!",
    "Not every shot is announced: Weavers and Bulwarks fire without a red line.",
    "In Endless your RANK rises every {rank_s} seconds, and the waves get harder.",
)
HOWTO_ENEMIES = "ENEMIES"
HOWTO_ENEMY_TEXT = {
    "drone": ("DRONE", "Flies straight, never shoots"),
    "weaver": ("WEAVER", "Waves up and down, shoots ahead"),
    "diver": ("DIVER", "Cuts across and bounces off the edges"),
    "charger": ("CHARGER", "Lines up with you, then charges"),
    "gunner": ("GUNNER", "Stops and takes aim at you"),
    "bulwark": ("BULWARK", "Tough. Always drops an upgrade"),
}
HOWTO_ELITE = "Elites wear other colors: twice the health, twice the points"
HOWTO_ASTEROIDS = "ASTEROIDS"
HOWTO_ASTEROID_LINES = (
    "They soak up bullets: a small one takes {ast_s}, a medium one {ast_m}, a large one {ast_l}. "
    "Plasma counts double.",
    "Large ones break in two. Crashing into one does not destroy it.",
)
HOWTO_BOSS = "FIGHTING A BOSS"
HOWTO_BOSS_LINES = (
    "Aim at the glowing core, the weak point. Some cores close: wait until they open.",
    "Grey sparks mean armor: that part soaks up your shots. Hit somewhere else.",
    "Marks on the health bar are phases. At each one the boss changes attacks and is briefly invulnerable.",
    "A thin line across the screen turns into a laser. Leave that height at once.",
    "Bombs only scratch a boss, but they switch off its lasers.",
    "Ramming does not hurt a boss, only you.",
    "Take too long and the boss gets angry. Even longer, and it escapes.",
)
HOWTO_CAMPAIGN = "CAMPAIGN RULES"
HOWTO_CAMPAIGN_LINES = (
    "{stages} stages, each with a boss at the end. Lives and upgrades carry over.",
    "Checkpoints: the start of the stage and the moment before the boss.",
    "Out of lives? You have {continues} continues per run, but your score goes back to zero.",
)

# ── Credits ──
CREDITS_TITLE = "CREDITS"
CREDITS_LINES = (
    ("DESIGN AND CODE", "Giovanni (evemilano) with Claude Code"),
    ("PIXEL ART AND AUDIO", "Generated by code in this repository"),
    ("ENGINE", "pygame-ce"),
    ("MACHINE LEARNING", "neat-python and NumPy"),
    ("FONT", "Yellow Star bitmap font"),
    ("LICENSE", "MIT - see LICENSE and THIRD_PARTY_LICENSES.txt"),
)
CREDITS_THANKS = "THANK YOU FOR PLAYING"

# ── AI lab ──
AILAB_TITLE = "AI LAB"
AILAB_PLAY_COOP = "PLAY CO-OP WITH AI"
AILAB_WATCH = "WATCH AI PLAY"
AILAB_TRAIN_FAST = "TRAIN FAST"
AILAB_TRAIN_WATCH = "TRAIN WATCH"
AILAB_DASHBOARD = "OPEN DASHBOARD"
AILAB_HOW = "HOW IT WORKS"
AILAB_DESC = {
    "coop": "Fly the endless mode with the best trained network",
    "watch": "The AI plays a demo run on its own (no training)",
    "train_fast": "The AI learns from every move it plays (PPO, no video)",
    "train_watch": "Watch NEAT breed networks, one game at a time (slow)",
    "dashboard": "Charts and tables of the training in your browser",
    "how": "How the AI pilot learns, in one page",
}
AILAB_STATUS = "STATUS"
AILAB_GENOME = "GENOME"
AILAB_NO_GENOME = "NOT TRAINED YET"
AILAB_GENOME_OK = "READY"
AILAB_GENOME_BAD = "INCOMPATIBLE"
AILAB_RECORD = "RECORD FITNESS"
AILAB_GENERATION = "GENERATION"
AILAB_ITERATION = "ITERATION"
AILAB_NO_NUMPY = "Fast training needs the numpy package"
AILAB_SAVED = "SAVED"
AILAB_AVG_SCORE = "AVG SCORE"
AILAB_AVG_TIME = "AVG SURVIVAL"
AILAB_SESSIONS = "YOUR RECORDED RUNS"
AILAB_BASELINE = "No genome: the demo uses the hand-written baseline policy"
AILAB_DASHBOARD_OPENED = "Dashboard opened in your browser"
AILAB_DASHBOARD_MISSING = "Dashboard not found"
TRAIN_CONFIRM_TITLE = "START FAST TRAINING?"
TRAIN_CONFIRM_MESSAGE = ("Training uses every CPU core but one and can run for hours. "
                         "ESC stops it: what it has learnt so far is saved.")
TRAIN_WATCH_CONFIRM_TITLE = "START VISUAL TRAINING?"
TRAIN_WATCH_CONFIRM_MESSAGE = ("Every genome plays on screen: slower than fast training. "
                               "ESC stops it and saves a checkpoint.")
HOW_TITLE = "HOW IT WORKS"
HOW_LINES = (
    "The AI pilot is a small neural network. It sees 40 numbers (its ship, how soon a",
    "threat hits each of 7 lanes, targets, pickups, its ally) and answers with 5: move",
    "up or down, left or right, fire, missile and bomb.",
    "",
    "It first learnt to copy a hand-written pilot. Training makes it better:",
    "",
    "TRAIN FAST (PPO) improves one network. It plays 56 games with small random",
    "variations; moves that went better than expected become more likely, the others",
    "less. Then it plays again.",
    "",
    "TRAIN WATCH (NEAT) evolves a population: the best networks breed and mutate, the",
    "rest are dropped. Slower, but fun to watch.",
    "",
    "A new network replaces the saved one only if it clearly wins over 200 test games.",
)

# ── Training ──
TRAINING_TITLE_FAST = "AI TRAINING"
TRAINING_TITLE_WATCH = "AI TRAINING - WATCH"
TRAINING_STARTING = "STARTING TRAINING..."
TRAINING_GENERATION = "GENERATION {gen}"
TRAINING_SESSION = "SESSION {time}"
TRAINING_RATE = "{rate} GEN/MIN"
TRAINING_ITERATION = "ITERATION {gen}"
TRAINING_ITERATION_RATE = "{rate} ITER/MIN"
TRAINING_PHASES = {
    "avvio": "Starting training",
    "rivalutazione": "Re-checking the record on the confirmation runs",
    "valutazione": "Evaluating the genomes of this generation",
    "partite": "Playing training games",
    "apprendimento": "Learning from the games",
    "validazione": "Selecting the best on fixed runs",
    "conferma": "Confirming the record candidate",
    "fermo": "Training stopped",
}
TRAINING_RECORD = "RECORD"
TRAINING_RECORD_SUB = "mean of {n} runs"
TRAINING_WAITING = "waiting for the first validation"
TRAINING_FIRST = "first record of this session"
TRAINING_IMPROVED = "+{delta} this session"
TRAINING_NO_NEW = "no new record this session"
TRAINING_RECORD_PLAY = "RECORD IN PLAY"
TRAINING_RECORD_PLAY_SUB = "{surv}s alive, rank {level}"
TRAINING_RECORD_PLAY_SUB2 = "{kills} kills, {lives} lost"
TRAINING_POP = "POPULATION"
TRAINING_POP_SUB = "10-gen rolling mean"
TRAINING_TREND_WAIT = "trend in {n} generations"
TRAINING_TREND_UP = "improving ({pct})"
TRAINING_TREND_DOWN = "dropping ({pct})"
TRAINING_TREND_FLAT = "stable, within noise"
TRAINING_SPECIES = "SPECIES"
TRAINING_SPECIES_SUB = "threshold {t}"
TRAINING_SPECIES_SUB2 = "max stall {stag} of {limit}"
TRAINING_GAMES = "TRAINING GAMES"
TRAINING_GAMES_SUB = "{n} games played"
TRAINING_GAMES_WAIT = "trend in {n} iterations"
TRAINING_CHECK = "LAST CHECK"
TRAINING_CHECK_NONE = "no check yet"
TRAINING_CHECK_GAIN = "{gain} vs record"
TRAINING_CHECK_NEXT = "next in {n} iterations"
TRAINING_CHART = "FITNESS (LAST 200 GENERATIONS)"
TRAINING_PPO_CHART = "FITNESS (LAST 200 ITERATIONS)"
TRAINING_PPO_CHART_EMPTY = "The chart appears after two iterations."
TRAINING_PPO_LEGEND = (("RECORD", "good"), ("CHECK", "info"), ("TRAINING GAMES", "accent"))
TRAINING_CHART_EMPTY = "The chart appears after two generations."
TRAINING_LEGEND = (("RECORD", "good"), ("BEST OF SELECTION", "info"), ("POP MEAN", "accent"))
TRAINING_KEYS_DASH = "DASHBOARD"
TRAINING_KEYS_STOP = "STOP AND SAVE"
TRAINING_NA = "N/A"
TRAINING_GAME_TOP = "GEN {gen}  GENOME {genome}/{total}  RUN {ep}/{eps}"
TRAINING_GAME_RECORD = "RECORD {record}"
TRAINING_GAME_SESSIONS = "HUMAN RUNS {n}"
TRAINING_GAME_BOTTOM = "SCORE {score}  LIVES {lives}  RANK {level}  FRAME {frame}"
TRAINING_VALIDATION = "GEN {gen}  {phase}"
TRAINING_VALIDATION_COUNT = "RUN {done} / {total}"
TRAINING_PHASE_SHORT = {
    "validazione": "SELECTING THE BEST",
    "conferma": "CONFIRMING THE CANDIDATE",
    "rivalutazione": "RE-CHECKING THE RECORD",
}
TRAINING_ERROR = "Training stopped by an error (see the console)"
TRAINING_STOPPED = "Training stopped, checkpoint saved"
