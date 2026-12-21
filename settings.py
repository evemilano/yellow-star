# ── Yellow Star - Configurazione ──

TITLE = "Yellow Star"

# Risoluzione logica: il display la scala a interi con pygame.SCALED (x2 a
# 720p, x3 a 1080p, vedi src/display.py). Tutte le costanti in pixel sono in
# pixel logici: da M2 (rules v2) sono la meta' di quelle a 1280x740
SCREEN_WIDTH = 640
SCREEN_HEIGHT = 360
FPS = 60

# Colori
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
YELLOW = (255, 255, 0)
RED = (255, 50, 50)
CYAN = (0, 255, 255)
GREEN = (0, 200, 80)
DARK_GREEN = (20, 80, 30)
BROWN = (100, 60, 30)
SKY_BLUE = (100, 160, 220)
LIGHT_BLUE = (150, 200, 240)
MOUNTAIN_FAR = (80, 100, 130)
MOUNTAIN_MID = (60, 80, 100)
MOUNTAIN_NEAR = (40, 60, 80)
GROUND_COLOR = (60, 130, 50)

# Giocatore (hitbox in src/dims.py, fissa: non cresce col livello weapon)
PLAYER_SPEED = 3
PLAYER_SHOOT_DELAY = 250  # millisecondi tra un colpo e l'altro
PLAYER_LIVES = 3
PLAYER_INVINCIBLE_TIME = 2000  # ms di invincibilità dopo essere colpito

# Proiettili
BULLET_SPEED = 6

# Nemici: archetipi, HP, punti e comportamenti in src/sim/enemies.py,
# hitbox in src/dims.py, ondate e rank in src/sim/director.py

# Asteroidi: distruttibili, compaiono a "campi" (src/sim/director.py)
ASTEROID_HP = {"s": 2, "m": 4, "l": 8}   # HP per taglia
ASTEROID_POINTS = 25                     # punti per ogni asteroide distrutto

# Missili (homing leggero, perforante)
MISSILE_SPEED = 5               # px per passo
MISSILE_TURN_DEG = 3.0          # virata massima per passo (gradi)
MISSILE_DAMAGE = 5              # punti di danno totali, distribuiti sui nemici attraversati
MISSILE_LIFETIME = 240          # passi di vita massima (4 s)
MISSILE_POWERUP_INTERVAL = 600  # passi tra due pickup missili (10 s costanti)
MISSILE_POWERUP_SPEED = 1      # velocità scorrimento del pickup
MISSILE_CAP = 5                 # missili trasportabili al massimo
AI_MISSILE_INTERVAL = 500      # ms minimi tra due missili dell'AI (output tenuto alto)

# ── Potenziamenti (drop dai nemici) ──
POWERUP_DROP_CHANCE = 0.10      # 10% probabilità di drop per uccisione
POWERUP_PITY_KILLS = 12         # drop garantito alla 12a uccisione a secco
POWERUP_SPEED = 1               # velocità scorrimento del power-up
MAXED_PICKUP_POINTS = 250       # punti di un potenziamento gia' al massimo
BOMB_FREEZE_DURATION = 1000     # ms di freeze spawn dopo bomba (bomba lv3+)
BOMB_FIELD_DURATION = 2000      # ms di campo protettivo dopo bomba (bomba lv5)

# ── Vite ──
LIVES_CAP = 5                   # vite massime (vita extra compresa)
# Vita extra a queste soglie di punteggio, poi ogni EXTRA_LIFE_STEP punti
EXTRA_LIFE_SCORES = (20000, 50000, 100000)
EXTRA_LIFE_STEP = 100000

# ── Proiettili nemici ──
ENEMY_BULLET_SPEED = 2.8           # pixel/passo a Normal, rank 1
ENEMY_BULLET_CAP = 150             # tetto dei proiettili nemici in volo

# ── Biomi dello sfondo (src/parallax.py, non piu' usato in gioco da M2) ──
BIOME_DURATION = 60000        # ms di permanenza in uno scenario (1 minuto)
BIOME_FADE_DURATION = 3000    # ms di dissolvenza tra uno scenario e l'altro
BIOME_SPACE_LEVEL = 90        # da questo livello lo sfondo diventa lo spazio

# Parallasse - paesaggio
PARALLAX_MOUNTAIN_FAR_SPEED = 0.3
PARALLAX_MOUNTAIN_MID_SPEED = 0.6
PARALLAX_MOUNTAIN_NEAR_SPEED = 1.0
PARALLAX_TREES_SPEED = 1.8
PARALLAX_GROUND_SPEED = 2.5
