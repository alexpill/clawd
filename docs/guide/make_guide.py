"""Builds Clawd's getting-started guide (HTML, then PDF through headless Chrome),
in English (clawd-guide.pdf) and French (clawd-guide-fr.pdf).

    python3 docs/guide/make_guide.py

The screens are redrawn with the same geometry as sketches/clawd/scenes.cpp,
so the guide shows exactly what Clawd displays.
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
REPO = "github:alexpill/clawd"

# ── Firmware palette ──────────────────────────────────────────────────────
BG = "#FF6A00"
INK = "#17110D"
CREAM = "#F2ECE2"
ON = "#5A2810"
HOT = "#FFF4E6"
WHITE = "#FFFFFF"
DEEP = "#D15700"   # bg × 0.82
OFF = "#E35E00"    # bg × 0.89
SWATCHES = ["#FF4A00", "#FF5A00", "#FF6A00", "#FF7400", "#FF7F00",
        "#FF8A00", "#FF9500", "#F26B1D", "#E2763A"]

# ── 5×7 font, Adafruit GFX style (6 px advance per character) ─────────────
GLYPHS = {
    "0": ".###.|#...#|#..##|#.#.#|##..#|#...#|.###.",
    "1": "..#..|.##..|..#..|..#..|..#..|..#..|.###.",
    "2": ".###.|#...#|....#|..##.|.#...|#....|#####",
    "3": "#####|...#.|..#..|...#.|....#|#...#|.###.",
    "4": "...#.|..##.|.#.#.|#..#.|#####|...#.|...#.",
    "5": "#####|#....|####.|....#|....#|#...#|.###.",
    "6": "..##.|.#...|#....|####.|#...#|#...#|.###.",
    "7": "#####|....#|...#.|..#..|.#...|.#...|.#...",
    "8": ".###.|#...#|#...#|.###.|#...#|#...#|.###.",
    "9": ".###.|#...#|#...#|.####|....#|...#.|.##..",
    "%": "##...|##..#|...#.|..#..|.#...|#..##|...##",
    "?": ".###.|#...#|....#|...#.|..#..|.....|..#..",
    "z": ".....|.....|#####|...#.|..#..|.#...|#####",
    "H": "#...#|#...#|#...#|#####|#...#|#...#|#...#",
    "e": ".....|.....|.###.|#...#|#####|#....|.###.",
    "o": ".....|.....|.###.|#...#|#...#|#...#|.###.",
    "C": ".###.|#...#|#....|#....|#....|#...#|.###.",
    "O": ".###.|#...#|#...#|#...#|#...#|#...#|.###.",
    "D": "###..|#..#.|#...#|#...#|#...#|#..#.|###..",
    "E": "#####|#....|#....|####.|#....|#....|#####",
    "S": ".####|#....|#....|.###.|....#|....#|####.",
    "a": ".....|.....|.###.|....#|.####|#...#|.####",
    "l": ".##..|..#..|..#..|..#..|..#..|..#..|.###.",
    "u": ".....|.....|#...#|#...#|#...#|#..##|.##.#",
    "t": ".#...|.#...|###..|.#...|.#...|.#..#|..##.",
    "!": "..#..|..#..|..#..|..#..|..#..|.....|..#..",
    " ": ".....|.....|.....|.....|.....|.....|.....",
}


class Screen:
    """A 240×240 screen drawn as rectangles, like Clawd's framebuffer."""

    def __init__(self, bg=BG):
        self.parts = [f'<rect width="240" height="240" fill="{bg}"/>']

    def rect(self, x, y, w, h, col):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{col}"/>')

    def text(self, s, x, y, size, col):
        for i, ch in enumerate(s):
            rows = GLYPHS[ch].split("|")
            for r, row in enumerate(rows):
                for c, px in enumerate(row):
                    if px == "#":
                        self.rect(x + (i * 6 + c) * size, y + r * size, size, size, col)

    def svg(self, cls=""):
        return (f'<svg class="screen {cls}" viewBox="0 0 240 240" shape-rendering="crispEdges">'
                + "".join(self.parts) + "</svg>")


EY = 60


def q4(v):
    return int(round(v / 4)) * 4


def eyes(s, dx, dy, h, y, col=INK):
    h = max(8, q4(h))
    cy = y + 32 + q4(dy)
    s.rect(32 + q4(dx), cy - h // 2, 32, h, col)
    s.rect(176 + q4(dx), cy - h // 2, 32, h, col)


def chevron(s, x, y, flip, col=INK):
    for r in range(7):
        k = r if r <= 3 else 6 - r
        if flip:
            k = 3 - k
        s.rect(x + k * 8, y + r * 8, 16, 8, col)


def spark(s, x, y, r, col=HOT):
    s.rect(x - 2, y - 2, 4, 4, col)
    for i in range(1, r + 1):
        s.rect(x - 2 + i * 4, y - 2, 4, 4, col)
        s.rect(x - 2 - i * 4, y - 2, 4, 4, col)
        s.rect(x - 2, y - 2 + i * 4, 4, 4, col)
        s.rect(x - 2, y - 2 - i * 4, 4, 4, col)


def bubble(s, x, y):
    s.rect(x, y, 52, 44, CREAM)
    s.rect(x + 4, y - 4, 44, 52, CREAM)
    s.rect(x + 8, y + 48, 8, 8, CREAM)
    s.rect(x + 4, y + 56, 4, 4, CREAM)
    s.text("?", x + 16, y + 6, 4, INK)


def quota(s, pct):
    y = 216
    hot = pct >= 80
    n = (pct + 5) // 10
    for i in range(10):
        s.rect(16 + i * 16, y, 13, 10, (HOT if hot else ON) if i < n else OFF)
    t = f"{pct}%"
    s.text(t, 224 - len(t) * 12 + 2, y - 3, 2, HOT if hot else ON)


def quota_zoom(pct=64):
    """The bar alone, enlarged."""
    sub = Screen()
    quota(sub, pct)
    body = "".join(sub.parts[1:])
    return (f'<svg class="bar" viewBox="8 204 224 30" shape-rendering="crispEdges">'
            f'<rect x="0" y="200" width="240" height="40" fill="{BG}"/>{body}</svg>')


def scene_idle(q=42, dx=0):
    s = Screen()
    eyes(s, dx, 0, 64, EY)
    quota(s, q)
    return s


def scene_working(q=42):
    s = Screen()
    eyes(s, 0, 10, 48, EY - 8)
    down = {4, 17}
    for r in range(3):
        for k in range(10 - r):
            d = (r * 10 + k) in down
            s.rect(32 + r * 8 + k * 18, 158 + r * 16 + (2 if d else 0), 14, 10, HOT if d else DEEP)
    quota(s, q)
    return s


def scene_waiting(q=42):
    s = Screen()
    eyes(s, 0, -4, 64, EY)
    bubble(s, 180, EY - 54)
    w = 8
    for x, y, ww, hh in ((0, 0, 240, w), (0, 240 - w, 240, w), (0, 0, w, 240), (240 - w, 0, w, 240)):
        s.rect(x, y, ww, hh, WHITE)
    quota(s, q)
    return s


def scene_done(q=42):
    s = Screen()
    chevron(s, 28, EY + 4, False)
    chevron(s, 172, EY + 4, True)
    for (x, y), r in zip(((118, 8), (100, 58), (150, 88), (206, -14)), (2, 1, 0, 1)):
        spark(s, x, EY + y, r)
    quota(s, q)
    return s


def scene_sleep():
    s = Screen("#B84C00")  # dimmed screen
    eyes(s, 0, 12, 8, EY)
    for p in (0.12, 0.45, 0.78):
        s.text("z", q4(168 + p * 36), q4(70 - p * 56), 2 if p < 0.5 else 3, INK)
    return s


def scene_pairing(code="482913"):
    s = Screen()
    eyes(s, 0, 8, 40, 16)
    s.text("CODE", 120 - 4 * 6, 100, 1, ON)
    s.text(code[:3], 18, 120, 5, INK)
    s.text(code[3:], 132, 120, 5, INK)
    for i in range(10):
        s.rect(40 + i * 16, 196, 12, 8, ON if i < 7 else OFF)
    return s


def scene_welcome():
    s = Screen()
    chevron(s, 28, EY - 4, False)
    chevron(s, 172, EY - 4, True)
    for (x, y), r in zip(((120, 0), (16, 20), (224, 30), (96, 76), (150, 96)), (3, 1, 2, 2, 0)):
        spark(s, x, EY + y, r)
    s.text("Hello!", 120 - 6 * 9, 176, 3, CREAM)
    return s


def scene_swatches():
    s = Screen("#000")
    for i, c in enumerate(SWATCHES):
        x, y = (i % 3) * 80, (i // 3) * 80
        s.rect(x, y, 80, 80, c)
        s.text(str(i + 1), x + 6, y + 6, 3, INK)
    return s


# ── The case, front view (after the printed model) ───────────────────────

def clawd(screen, cls=""):
    """The whole Clawd: body, arms, legs, screen."""
    body = "#F26A12"
    side = "#C9520A"
    shade = "#DE5F0C"
    return f'''<svg class="clawd {cls}" viewBox="0 0 400 380">
  <rect x="22" y="132" width="40" height="92" fill="{side}"/>
  <rect x="338" y="132" width="40" height="92" fill="{side}"/>
  <rect x="62" y="270" width="64" height="100" fill="{shade}"/>
  <rect x="148" y="270" width="26" height="100" fill="{shade}"/>
  <rect x="226" y="270" width="26" height="100" fill="{shade}"/>
  <rect x="274" y="270" width="64" height="100" fill="{shade}"/>
  <rect x="62" y="20" width="276" height="270" fill="{body}"/>
  <rect x="62" y="20" width="276" height="10" fill="#FF8A3D"/>
  <rect x="92" y="44" width="216" height="216" fill="#1E1611"/>
  <foreignObject x="100" y="52" width="200" height="200">{screen.svg()}</foreignObject>
</svg>'''


def code(cmd):
    return f'<div class="cmd"><span class="prompt">$</span> {cmd}</div>'


# ── Text, per language ───────────────────────────────────────────────────────

TEXT = {
"en": dict(
    lang="en", title="Clawd — Getting started",
    kicker="Getting started", tagline="The little desk buddy<br>that keeps an eye on Claude Code.",
    foot=["USB · Bluetooth", "Linux · macOS", "Secret Santa edition 2026"],
    hello_h="Nice to meet you.",
    hello_lead="Claude is busy, so are you. No more flipping back to the window every two minutes to see whether "
               "it's done or waiting for your answer: Clawd tells you at a glance.",
    feats=[("Follows Claude live", "It types while Claude works, waves when Claude has a question, "
            "and cheers when it's done."),
           ("Your quota at a glance", "Ten little blocks at the bottom of the screen: your Claude usage over "
            "the 5-hour window."),
           ("Only listens to you", "Code pairing, encrypted messages. In the open space, nobody else can "
            "control it."),
           ("Wireless, if you like", "Plugged into the computer or sitting on any charger: it switches from "
            "USB to Bluetooth on its own.")],
    need_h="What you need",
    need=["A <b>Linux</b> or <b>macOS</b> computer with <b>Nix</b>",
          "<b>Claude Code</b> (desktop app or terminal, either works)",
          "A <b>USB-C</b> cable that carries data, for the first time"],
    states_h="What Clawd tells you.",
    states=[("It types", "Claude is working. Go grab a coffee, it's got this.", ""),
            ("It waves", "\"?\" bubble and a pulsing white frame: Claude is waiting for your answer. Come back!",
             "top priority"),
            ("It beams", "All done! The squinting eyes stay for 15&nbsp;minutes, so you have time to look."),
            ("It watches", "Nothing going on. It blinks and glances around."),
            ("It sleeps", "The computer is off or too far away. It dims its light and waits.")],
    states_note="Several Claude sessions open? Clawd shows the most urgent one: a question wins over work in progress.",
    quota_h="The quota bar.",
    quota_lead="Claude Code limits how much you can use over a rolling 5-hour window. Clawd shows where you "
               "stand, without opening any menu.",
    quota_ex=[("30%", "Easy going."), ("64%", "Warming up."), ("86%", "Above 80%, the bar turns white.")],
    zoom=["Each block = 10% of your 5-hour window", "the exact number"],
    zoom_p="When the window ends, the bar goes back to zero on its own.",
    how_h="How it knows",
    how_p="During setup, Clawd offers a small plugin for Claude Code. It picks up the percentage Claude "
          "already receives and writes it to a file on your computer. No network, no credentials, nothing else.",
    without_h="Rather not?",
    without_p="Decline the plugin during setup, or hide the bar whenever you like:",
    install_h="Setup.", install_soft="Three minutes, tops.",
    steps=[("Install the tool", "One command, with Nix:"),
           ("Plug Clawd in and start the wizard", "USB cable to the computer (or Clawd powered on right next "
            "to it, over Bluetooth)."),
           ("Type the code", "Clawd shows six digits: type them in. You have two minutes; the bar at the "
            "bottom counts down."),
           ("Say yes (or no)", "The wizard asks before anything: the <b>quota plugin</b>, <b>autostart</b> when you "
            "log in and, on Linux if needed, <b>USB access</b> for this Clawd. Your call.")],
    welcome_h="Clawd says hello.",
    welcome_p="That's it. It now follows your Claude, and you can unplug it and put it on a charger: it "
              "switches to Bluetooth by itself.",
    settings_h="Your way.",
    settings_cols=["Want to…", "Command"],
    settings=[("See the settings", "clawd config"), ("Dim the light", "clawd config brightness 60"),
              ("Match the color to the case", "clawd config color"),
              ("Make it sleep sooner", "clawd config sleep 60"),
              ("Keep \"done\" for less time", "clawd config done 5"),
              ("Hide the quota bar", "clawd config quota off"),
              ("Know what it shows, and why", "clawd status"),
              ("See all its states", "clawd demo")],
    swatch_p="<b>The right shade.</b> <code>clawd config color</code> shows nine numbered oranges. Put "
             "Clawd next to its case and pick the one that blends in best.",
    hm_h="Team home-manager?",
    hm_p="The service is then managed by your config. <code>clawd setup</code> notices and only handles "
         "pairing and the plugin.",
    faq_h="If something's off.",
    faq=[("Clawd doesn't move", "Run <code>clawd doctor</code>: it checks everything and tells you what to do."),
         ("Linux refuses the USB port", "Clawd then works over Bluetooth. For the cable, run <code>clawd setup</code> "
          "again: it offers a rule for this Clawd only, and asks first."),
         ("No Bluetooth", "Check that it's on: <code>bluetoothctl power on</code>. Clawd should be within a "
          "few meters."),
         ("No quota bar", "It appears after the first message in a <i>new</i> Claude session."),
         ("It sleeps while I work", "The service isn't running: <code>clawd setup</code> reinstalls it, or run "
          "<code>clawd run</code>."),
         ("Start from scratch", "<code>clawd reset</code>, <b>over a USB cable only</b>: nobody can reset "
          "your Clawd remotely. No need to open the case."),
         ("Remove it all", "<code>clawd uninstall</code> removes the service, the plugin, the pairing and every file it made."),
         ("What about my data?", "Nothing leaves your computer. Clawd only receives a state (working, "
          "waiting…) and a percentage. Never your prompts or your code.")],
    merry="Merry Christmas!",
    signed="Handmade with a soldering iron, a 3D printer<br>and plenty of coffee. Your Secret Santa.",
    specs=[("Brain", "ESP32-C3"), ("Screen", "1.54\" · 240×240"), ("Link", "USB-C · Bluetooth LE"),
           ("Security", "Code pairing · HMAC-SHA256")],
    credits="Based on <b>clawd-mochi</b> by Yousuf Amanuel (MIT license) for the case and the original idea. "
            "Claude and Claude Code are Anthropic products; this little guy is a personal, unofficial project.",
),
"fr": dict(
    lang="fr", title="Clawd — Guide de démarrage",
    kicker="Guide de démarrage", tagline="Le petit compagnon de bureau<br>qui garde un œil sur Claude Code.",
    foot=["USB · Bluetooth", "Linux · macOS", "Édition Père Noël secret 2026"],
    hello_h="Enchanté.",
    hello_lead="Claude bosse, toi aussi. Plus besoin de revenir sur la fenêtre toutes les deux minutes pour voir "
               "s'il a fini ou s'il attend ta réponse&nbsp;: Clawd te le dit, d'un coup d'œil.",
    feats=[("Il suit Claude en direct", "Il tape quand Claude travaille, te fait signe quand il a une question, "
            "se réjouit quand c'est fini."),
           ("Ton quota en un regard", "Dix petits blocs en bas de l'écran&nbsp;: ta consommation Claude sur la "
            "fenêtre de 5 heures."),
           ("Il n'écoute que toi", "Appairage par code, échanges chiffrés. Dans l'open space, personne d'autre "
            "ne peut le piloter."),
           ("Sans fil, si tu veux", "Branché à l'ordi ou posé sur n'importe quel chargeur&nbsp;: il passe tout "
            "seul de l'USB au Bluetooth.")],
    need_h="Ce qu'il te faut",
    need=["Un ordi sous <b>Linux</b> ou <b>macOS</b>, avec <b>Nix</b>",
          "<b>Claude Code</b> (l'app de bureau ou le terminal, peu importe)",
          "Un câble <b>USB-C</b> qui transporte les données, pour la première fois"],
    states_h="Ce que Clawd te dit.",
    states=[("Il tape", "Claude travaille. Va te chercher un café, il s'occupe de tout.", ""),
            ("Il te fait signe", "Bulle « ? » et cadre blanc qui pulse&nbsp;: Claude attend ta réponse. "
             "Reviens vite&nbsp;!", "prioritaire"),
            ("Il est content", "C'est fini&nbsp;! Les yeux plissés restent 15&nbsp;minutes, le temps que tu passes voir."),
            ("Il t'observe", "Rien en cours. Il cligne des yeux et regarde autour de lui."),
            ("Il dort", "L'ordinateur est éteint ou trop loin. Il baisse sa lumière et attend.")],
    states_note="Plusieurs sessions Claude ouvertes&nbsp;? Clawd montre la plus urgente&nbsp;: une question "
                "l'emporte sur le travail en cours.",
    quota_h="La barre de quota.",
    quota_lead="Claude Code limite ce que tu peux consommer sur une fenêtre glissante de 5&nbsp;heures. Clawd te "
               "montre où tu en es, sans ouvrir aucun menu.",
    quota_ex=[("30&nbsp;%", "Tranquille."), ("64&nbsp;%", "Ça chauffe un peu."),
              ("86&nbsp;%", "Au-delà de 80&nbsp;%, la barre devient blanche.")],
    zoom=["Chaque bloc = 10&nbsp;% de ta fenêtre de 5&nbsp;h", "le chiffre exact"],
    zoom_p="Quand la fenêtre se termine, la barre repart de zéro toute seule.",
    how_h="Comment il le sait",
    how_p="Pendant l'installation, Clawd te propose un petit plugin pour Claude Code. Il récupère le "
          "pourcentage que Claude reçoit déjà, et l'écrit dans un fichier sur ton ordi. Pas de réseau, pas "
          "d'identifiant, rien d'autre.",
    without_h="Tu préfères sans&nbsp;?",
    without_p="Refuse le plugin à l'installation, ou cache la barre quand tu veux&nbsp;:",
    install_h="Installation.", install_soft="Trois minutes, chrono.",
    steps=[("Installe l'outil", "Une seule commande, avec Nix&nbsp;:"),
           ("Branche Clawd et lance l'assistant", "Câble USB vers l'ordi (ou Clawd allumé juste à côté, en "
            "Bluetooth)."),
           ("Recopie le code", "Clawd affiche six chiffres&nbsp;: tape-les. Tu as deux minutes, la barre du bas "
            "égrène le temps."),
           ("Dis oui (ou non)", "L'assistant demande avant tout&nbsp;: le <b>plugin de quota</b>, le <b>démarrage "
            "automatique</b> à l'ouverture de ta session et, sous Linux si besoin, l'<b>accès USB</b> pour ce "
            "Clawd. C'est toi qui choisis.")],
    welcome_h="Clawd te dit bonjour.",
    welcome_p="C'est tout. Il suit maintenant ton Claude, et tu peux le débrancher pour le poser sur un "
              "chargeur&nbsp;: il passe en Bluetooth tout seul.",
    settings_h="À ta façon.",
    settings_cols=["Envie de…", "Commande"],
    settings=[("Voir les réglages", "clawd config"), ("Baisser la lumière", "clawd config brightness 60"),
              ("Accorder la couleur au boîtier", "clawd config color"),
              ("Le faire dormir plus tôt", "clawd config sleep 60"),
              ("Garder « fini » moins longtemps", "clawd config done 5"),
              ("Cacher la barre de quota", "clawd config quota off"),
              ("Savoir ce qu'il affiche, et pourquoi", "clawd status"),
              ("Voir tous ses états défiler", "clawd demo")],
    swatch_p="<b>La bonne nuance.</b> <code>clawd config color</code> affiche neuf oranges numérotés. Pose "
             "Clawd à côté de son boîtier et choisis celui qui se fond le mieux.",
    hm_h="Team home-manager&nbsp;?",
    hm_p="Le service est alors géré par ta config. <code>clawd setup</code> s'en rend compte et ne s'occupe "
         "plus que de l'appairage et du plugin.",
    faq_h="Si ça coince.",
    faq=[("Clawd ne bouge pas", "Lance <code>clawd doctor</code>&nbsp;: il vérifie tout et te dit quoi faire."),
         ("Linux refuse le port USB", "Clawd passe alors par le Bluetooth. Pour le câble, relance <code>clawd setup</code>&nbsp;: "
          "il propose une règle pour ce Clawd seulement, et demande avant."),
         ("Pas de Bluetooth", "Vérifie qu'il est allumé&nbsp;: <code>bluetoothctl power on</code>. Clawd doit "
          "être à quelques mètres."),
         ("Pas de barre de quota", "Elle apparaît après le premier message dans une <i>nouvelle</i> session Claude."),
         ("Il dort alors que je bosse", "Le service ne tourne pas&nbsp;: <code>clawd setup</code> le réinstalle, "
          "ou lance <code>clawd run</code>."),
         ("Repartir de zéro", "<code>clawd reset</code>, <b>par câble USB uniquement</b>&nbsp;: personne ne peut "
          "réinitialiser ton Clawd à distance. Pas besoin d'ouvrir le boîtier."),
         ("Tout enlever de l'ordi", "<code>clawd uninstall</code> retire le service, le plugin, l'appairage et tous ses fichiers."),
         ("Et mes données&nbsp;?", "Rien ne quitte ton ordinateur. Clawd ne reçoit qu'un état (travaille, "
          "attend…) et un pourcentage. Jamais tes prompts ni ton code.")],
    merry="Joyeux Noël&nbsp;!",
    signed="Fait main, avec un fer à souder, une imprimante 3D<br>et pas mal de café. Ton Père Noël secret.",
    specs=[("Cerveau", "ESP32-C3"), ("Écran", "1,54\" · 240×240"), ("Liaison", "USB-C · Bluetooth LE"),
           ("Sécurité", "Appairage par code · HMAC-SHA256")],
    credits="D'après <b>clawd-mochi</b> de Yousuf Amanuel (licence MIT) pour le boîtier et l'idée d'origine. "
            "Claude et Claude Code sont des produits d'Anthropic&nbsp;; ce petit bonhomme est un projet perso, "
            "non officiel.",
),
}


# ── The pages ────────────────────────────────────────────────────────────────

def pages(T):
    p = []

    # 1. Cover
    foot = "".join(f"<span>{x}</span>" for x in T["foot"])
    p.append(f'''
<section class="page cover">
  <div class="cover-top"><div class="kicker">{T["kicker"]}</div></div>
  <div class="hero">{clawd(scene_idle(42))}</div>
  <h1>Clawd</h1>
  <p class="tagline">{T["tagline"]}</p>
  <div class="cover-foot">{foot}</div>
</section>''')

    # 2. Hello
    icons = [scene_working(), scene_idle(64), scene_pairing(), scene_sleep()]
    feats = "".join(f'<div class="feat"><div class="ico">{ic.svg("mini")}</div><h3>{h}</h3><p>{t}</p></div>'
                    for ic, (h, t) in zip(icons, T["feats"]))
    need = "".join(f"<li>{x}</li>" for x in T["need"])
    p.append(f'''
<section class="page">
  <div class="num">01</div>
  <h2>{T["hello_h"]}</h2>
  <p class="lead">{T["hello_lead"]}</p>
  <div class="features">{feats}</div>
  <div class="need"><h4>{T["need_h"]}</h4><ul>{need}</ul></div>
</section>''')

    # 3. States
    screens = [scene_working(), scene_waiting(), scene_done(), scene_idle(), scene_sleep()]
    rows = ""
    for sc, st in zip(screens, T["states"]):
        h, t = st[0], st[1]
        tag = st[2] if len(st) > 2 else ""
        rows += (f'<div class="state"><div class="frame">{sc.svg()}</div><div><h3>{h}'
                 f'{f" <span class=tag>{tag}</span>" if tag else ""}</h3><p>{t}</p></div></div>')
    p.append(f'''
<section class="page">
  <div class="num">02</div>
  <h2>{T["states_h"]}</h2>
  <div class="states">{rows}</div>
  <p class="note">{T["states_note"]}</p>
</section>''')

    # 4. Quota
    ex = "".join(f'<div class="qd"><div class="frame">{sc.svg()}</div><p><b>{a}</b><br>{b}</p></div>'
                 for sc, (a, b) in zip([scene_idle(30), scene_working(64), scene_idle(86)], T["quota_ex"]))
    p.append(f'''
<section class="page">
  <div class="num">03</div>
  <h2>{T["quota_h"]}</h2>
  <p class="lead">{T["quota_lead"]}</p>
  <div class="quota-demo">{ex}</div>
  <div class="zoom">{quota_zoom()}
    <div class="zoom-labels"><span>{T["zoom"][0]}</span><span>{T["zoom"][1]}</span></div>
    <p>{T["zoom_p"]}</p></div>
  <div class="split">
    <div><h3>{T["how_h"]}</h3><p>{T["how_p"]}</p></div>
    <div><h3>{T["without_h"]}</h3><p>{T["without_p"]}</p>{code("clawd config quota off")}</div>
  </div>
</section>''')

    # 5. Setup
    s1, s2, s3, s4 = T["steps"]
    p.append(f'''
<section class="page">
  <div class="num">04</div>
  <h2>{T["install_h"]}<br><span class="soft">{T["install_soft"]}</span></h2>
  <ol class="steps">
    <li><div class="step-n">1</div><div><h3>{s1[0]}</h3><p>{s1[1]}</p>{code(f"nix profile add {REPO}#clawd")}</div></li>
    <li><div class="step-n">2</div><div><h3>{s2[0]}</h3><p>{s2[1]}</p>{code("clawd setup")}</div></li>
    <li class="with-screen"><div class="step-n">3</div><div><h3>{s3[0]}</h3><p>{s3[1]}</p></div>
      <div class="frame small">{scene_pairing().svg()}</div></li>
    <li><div class="step-n">4</div><div><h3>{s4[0]}</h3><p>{s4[1]}</p></div></li>
  </ol>
  <div class="done-row"><div class="frame small">{scene_welcome().svg()}</div>
    <p><b>{T["welcome_h"]}</b><br>{T["welcome_p"]}</p></div>
</section>''')

    # 6. Settings + home-manager
    rows = "".join(f"<tr><td>{a}</td><td><code>{b}</code></td></tr>" for a, b in T["settings"])
    p.append(f'''
<section class="page">
  <div class="num">05</div>
  <h2>{T["settings_h"]}</h2>
  <table class="settings"><tr><th>{T["settings_cols"][0]}</th><th>{T["settings_cols"][1]}</th></tr>{rows}</table>
  <div class="split">
    <div class="mire-box"><div class="frame small">{scene_swatches().svg()}</div><p>{T["swatch_p"]}</p></div>
    <div class="nixbox"><h3>{T["hm_h"]}</h3>
      <pre>imports = [ clawd.homeManagerModules.default ];
services.clawd.enable = true;</pre>
      <p>{T["hm_p"]}</p></div>
  </div>
</section>''')

    # 7. Troubleshooting
    items = "".join(f'<div class="faq"><h3>{q}</h3><p>{a}</p></div>' for q, a in T["faq"])
    p.append(f'''
<section class="page">
  <div class="num">06</div>
  <h2>{T["faq_h"]}</h2>
  <div class="faqs">{items}</div>
</section>''')

    # 8. Back cover
    specs = "".join(f"<div><b>{a}</b>{b}</div>" for a, b in T["specs"])
    p.append(f'''
<section class="page back">
  <div class="hero small">{clawd(scene_done(42))}</div>
  <p class="merry">{T["merry"]}</p>
  <p class="signed">{T["signed"]}</p>
  <div class="specs">{specs}</div>
  <p class="credits">{T["credits"]}</p>
</section>''')
    return "\n".join(p)


CSS = """
@page { size: 148mm 210mm; margin: 0; }
* { box-sizing: border-box; margin: 0; padding: 0; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: "Avenir Next", Avenir, "Helvetica Neue", sans-serif; color: #2A1E16; background: #ddd; }
.page { width: 148mm; height: 210mm; padding: 15mm 13mm 12mm; background: #FBF7F1; position: relative;
        overflow: hidden; page-break-after: always; break-after: page; }
@media screen { .page { margin: 10mm auto; box-shadow: 0 2px 12px rgba(0,0,0,.2); } }
h1 { font-weight: 800; font-size: 64pt; letter-spacing: -2pt; line-height: 1; }
h2 { font-weight: 800; font-size: 25pt; letter-spacing: -.6pt; line-height: 1.05; margin-bottom: 5mm; color: #1E1611; }
h2 .soft { color: #FF6A00; }
h3 { font-weight: 700; font-size: 10.5pt; margin-bottom: 1mm; color: #1E1611; }
h4 { font-weight: 700; font-size: 8pt; text-transform: uppercase; letter-spacing: 1.2pt; color: #FF6A00; margin-bottom: 2mm; }
p, li, td { font-size: 9.6pt; line-height: 1.45; }
.lead { font-size: 11.5pt; line-height: 1.45; margin-bottom: 7mm; color: #4A3A2E; }
.num { position: absolute; top: 12mm; right: 13mm; font-weight: 800; font-size: 9pt; color: #FF6A00;
       letter-spacing: 1pt; }
.num::before { content: ""; display: inline-block; width: 8mm; height: 2pt; background: #FF6A00;
       vertical-align: middle; margin-right: 2mm; }
code, .cmd, pre { font-family: "SF Mono", Menlo, monospace; }
code { font-size: 8pt; background: #F0E6DA; padding: .3mm 1.2mm; border-radius: 1mm; color: #5A2810; white-space: nowrap; }
.cmd { background: #1E1611; color: #FBF7F1; font-size: 8.6pt; padding: 3mm 4mm; border-radius: 2mm; margin-top: 2mm; }
.cmd .prompt { color: #FF6A00; margin-right: 1.5mm; }
pre { background: #1E1611; color: #FBF7F1; font-size: 7.6pt; padding: 3mm 4mm; border-radius: 2mm; margin: 2mm 0; line-height: 1.5; }
.screen { display: block; width: 100%; height: 100%; }
.frame { background: #1E1611; padding: 2.2mm; border-radius: 2.5mm; width: 32mm; height: 32mm; flex: none; }
.frame.small { width: 27mm; height: 27mm; padding: 1.8mm; }
.clawd { display: block; width: 100%; height: auto; }

/* Cover */
.cover { background: #FF6A00; color: #1E1611; padding: 14mm 13mm; }
.cover .kicker { font-weight: 700; font-size: 9pt; text-transform: uppercase; letter-spacing: 2.5pt; }
.cover .hero { width: 98mm; margin: 14mm auto 8mm; filter: drop-shadow(0 4mm 0 rgba(90,40,16,.25)); }
.cover .hero .clawd rect:first-child {}
.cover h1 { text-align: center; color: #1E1611; }
.cover .tagline { text-align: center; font-size: 12.5pt; line-height: 1.4; margin-top: 3mm; font-weight: 500; }
.cover-foot { position: absolute; bottom: 12mm; left: 13mm; right: 13mm; display: flex; justify-content: space-between;
        font-size: 7.5pt; font-weight: 700; text-transform: uppercase; letter-spacing: 1pt; border-top: 1.2pt solid #1E1611; padding-top: 3mm; }
.cover .clawd [fill="#F26A12"] { fill: #E45400; }
.cover .clawd [fill="#FF8A3D"] { fill: #F26A12; }
.cover .clawd [fill="#C9520A"] { fill: #B54200; }
.cover .clawd [fill="#DE5F0C"] { fill: #C94A00; }

/* Hello */
.features { display: grid; grid-template-columns: 1fr 1fr; gap: 7mm 6mm; margin-bottom: 9mm; }
.feat .ico { width: 17mm; height: 17mm; background: #1E1611; padding: 1mm; border-radius: 1.5mm; margin-bottom: 2.5mm; }
.feat p { color: #5A4A3E; font-size: 9pt; }
.need { background: #FFF; border: 1pt solid #F0E2D2; border-radius: 3mm; padding: 4mm 5mm; }
.need ul { list-style: none; }
.need li { padding-left: 5mm; position: relative; margin: 1mm 0; }
.need li::before { content: ""; position: absolute; left: 0; top: 1.6mm; width: 2mm; height: 2mm; background: #FF6A00; }

/* States */
.states { display: flex; flex-direction: column; gap: 4.5mm; }
.state { display: flex; gap: 5mm; align-items: center; }
.state .frame { width: 28mm; height: 28mm; padding: 1.8mm; }
.state p { color: #5A4A3E; }
.state h3 { font-size: 12pt; }
.tag { font-size: 6.5pt; font-weight: 700; text-transform: uppercase; letter-spacing: .8pt; background: #FF6A00;
       color: #fff; padding: .4mm 1.6mm; border-radius: 1mm; vertical-align: 1pt; margin-left: 1mm; }
.note { margin-top: 5mm; font-size: 8.5pt; color: #7A6656; border-left: 2pt solid #FF6A00; padding-left: 3mm; }

/* Quota */
.quota-demo { display: flex; justify-content: space-between; margin-bottom: 8mm; }
.qd { width: 37mm; }
.qd .frame { width: 37mm; height: 37mm; }
.qd p { margin-top: 2.5mm; font-size: 9pt; color: #5A4A3E; }
.split { display: grid; grid-template-columns: 1fr 1fr; gap: 6mm; }
.split p { color: #5A4A3E; font-size: 9pt; }

.zoom { background: #FF6A00; border-radius: 3mm; padding: 5mm 6mm 4mm; margin-bottom: 8mm; }
.zoom .bar { display: block; width: 100%; height: auto; }
.zoom-labels { display: flex; justify-content: space-between; font-size: 7.5pt; font-weight: 700; color: #5A2810;
               margin-top: 2mm; text-transform: uppercase; letter-spacing: .6pt; }
.zoom p { font-size: 9pt; color: #1E1611; margin-top: 3mm; }

/* Installation */
.steps { list-style: none; display: flex; flex-direction: column; gap: 4.5mm; }
.steps li { display: flex; gap: 4mm; align-items: flex-start; }
.steps li > div:nth-child(2) { flex: 1; }
.steps p { color: #5A4A3E; font-size: 8.6pt; }
.step-n { flex: none; width: 8mm; height: 8mm; background: #FF6A00; color: #fff; font-weight: 800; font-size: 11pt;
          display: flex; align-items: center; justify-content: center; border-radius: 1.5mm; }
.steps li.with-screen { align-items: center; }
.done-row { display: flex; gap: 5mm; align-items: center; margin-top: 6mm; background: #FFF; border: 1pt solid #F0E2D2;
            border-radius: 3mm; padding: 3.5mm; }
.done-row p { font-size: 8.6pt; color: #5A4A3E; }

/* Settings */
.settings { width: 100%; border-collapse: collapse; margin-bottom: 7mm; }
.settings th { text-align: left; font-size: 7pt; text-transform: uppercase; letter-spacing: 1pt; color: #FF6A00;
               padding-bottom: 2mm; border-bottom: 1.2pt solid #1E1611; }
.settings td { padding: 2.4mm 0; border-bottom: .6pt solid #EADDCD; font-size: 8.6pt; }
.mire-box .frame { margin-bottom: 3mm; }
.mire-box p, .nixbox p { font-size: 8.3pt; color: #5A4A3E; }

/* FAQ */
.faqs { display: grid; grid-template-columns: 1fr 1fr; gap: 8mm 6mm; }
.faq { border-top: 1.2pt solid #1E1611; padding-top: 2.5mm; }
.faq p { color: #5A4A3E; font-size: 9pt; }
.faq h3 { font-size: 11pt; }

/* Back cover */
.back { background: #1E1611; color: #FBF7F1; text-align: center; }
.back .hero { width: 70mm; margin: 6mm auto 7mm; }
.merry { font-weight: 800; font-size: 34pt; letter-spacing: -1pt; color: #FF6A00; }
.signed { font-size: 10pt; line-height: 1.5; margin-top: 3mm; color: #E8DCCD; }
.specs { display: grid; grid-template-columns: 1fr 1fr; gap: 3mm; margin: 10mm 0 0; text-align: left; }
.specs div { border-top: 1pt solid #5A4A3E; padding-top: 2mm; font-size: 8.5pt; color: #E8DCCD; }
.specs b { display: block; font-size: 6.5pt; text-transform: uppercase; letter-spacing: 1pt; color: #FF6A00; margin-bottom: .5mm; }
.credits { position: absolute; bottom: 11mm; left: 13mm; right: 13mm; font-size: 6.5pt; color: #9A8676; line-height: 1.5; }
"""


def render(lang, out_pdf):
    T = TEXT[lang]
    html = f"""<!DOCTYPE html>
<html lang="{T['lang']}"><head><meta charset="utf-8"><title>{T['title']}</title>
<style>{CSS}</style></head><body>
{pages(T)}
</body></html>"""
    out_html = HERE / f"{out_pdf.stem}.html"
    out_html.write_text(html)
    chrome = shutil.which("chromium") or shutil.which("google-chrome") or \
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    subprocess.run([chrome, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={out_pdf}", out_html.as_uri()],
                   check=True, capture_output=True)
    print(out_pdf)


def build():
    render("en", HERE / "clawd-guide.pdf")
    render("fr", HERE / "clawd-guide-fr.pdf")


if __name__ == "__main__":
    sys.exit(build())
