"""La commande `clawd`."""
import argparse
import asyncio
import os
import socket
import sys
import time

from . import __version__, claude, config, daemon, device, plugin, service

OK, KO, DOT = "✓", "✗", "·"


class Abort(Exception):
    """L'utilisateur a quitté (Ctrl-C, Ctrl-D)."""


async def prompt(question):
    """input() sans bloquer la boucle : la liaison Bluetooth reste vivante."""
    try:
        return (await asyncio.to_thread(input, question)).strip()
    except EOFError:
        print()
        raise Abort()


def ask_yes(question, default=True):
    hint = "[O/n]" if default else "[o/N]"
    while True:
        try:
            a = input(f"{question} {hint} ").strip().lower()
        except EOFError:
            return default
        if not a:
            return default
        if a in ("o", "oui", "y", "yes"):
            return True
        if a in ("n", "non", "no"):
            return False


# ── Accès à Clawd : par le service s'il tourne, sinon en direct ─────────────

class Remote:
    """Même interface que device.Clawd, mais via le service en fond."""

    def __init__(self, transport):
        self.transport = transport

    async def cmd(self, line):
        r = await daemon.ask(line)
        if not r or not r.get("ok"):
            raise device.ClawdError((r or {}).get("error", "le service ne répond pas"))
        return r["lines"]

    async def close(self):
        pass


async def open_clawd(cfg, need_usb=False):
    st = await daemon.ask("@status")
    if st and st.get("connected") and (not need_usb or st.get("transport") == "usb"):
        return Remote(st["transport"])
    if need_usb:
        c = await device.find_usb()
        if c:
            return c
        return None
    c = await device.connect(cfg)
    return c


def transport_of(c):
    return c.transport if isinstance(c, Remote) else c.link.kind


# ── setup ────────────────────────────────────────────────────────────────────

async def find_any():
    print(f"{DOT} Recherche de Clawd en USB…")
    c = await device.find_usb()
    if c:
        return c
    print(f"{DOT} Pas en USB. Recherche en Bluetooth (10 s)…")
    found = await device.scan_ble(10)
    if not found:
        return None
    if len(found) == 1:
        dev = found[0][0]
    else:
        for i, (_, name) in enumerate(found, 1):
            print(f"  {i}. {name}")
        while True:
            a = await prompt("Lequel ? ")
            if a.isdigit() and 1 <= int(a) <= len(found):
                dev = found[int(a) - 1][0]
                break
    return await device.open_ble(dev)


async def pair(c, cfg):
    await c.cmd("pair start")
    host = socket.gethostname().split(".")[0][:20] or "ordinateur"
    for _ in range(5):
        try:
            code = (await prompt("Code à 6 chiffres affiché sur Clawd : ")).replace(" ", "")
        except Abort:
            await c.cmd("pair cancel")
            raise
        try:
            lines = await c.cmd(f"pair {code} {host}")
        except device.ClawdError as e:
            print(f"  {KO} {e}")
            if "annule" in str(e) or "pas d'appairage" in str(e):
                print(f"  {DOT} Nouveau code…")
                await c.cmd("pair start")
            continue
        _, host_id, key = lines[-1].split()
        cfg.update(host_id=host_id, key=key, name=c.info.get("name"), paired_at=int(time.time()))
        config.save(cfg)
        return True
    await c.cmd("pair cancel")
    return False


async def welcome_via_service(wait=20):
    """Le service vient de démarrer : on attend qu'il trouve Clawd pour dire bonjour."""
    for _ in range(wait):
        st = await daemon.ask("@status")
        if st and st.get("connected"):
            await daemon.ask("welcome")
            return True
        await asyncio.sleep(1)
    print(f"{DOT} Le service cherche encore Clawd ; « clawd status » pour suivre.")
    return False


async def setup(_args):
    print("\n🦀 Installation de Clawd\n")
    cfg = config.load()

    restart = False
    if await daemon.ask("@status") is not None:
        if service.is_active():
            print(f"{DOT} Pause du service en fond le temps de l'installation.")
            service.stop()
            restart = True
            await asyncio.sleep(1)
        else:
            print(f"{KO} « clawd run » tourne déjà dans un terminal : arrête-le puis relance clawd setup.")
            return 1

    # 1. Appairage
    print("1. Appairage. Branche Clawd en USB, ou allume-le près de l'ordinateur.")
    c = await find_any()
    if not c:
        print(f"{KO} Clawd introuvable. Vérifie qu'il est allumé (logo puis visage),")
        print("  et que le Bluetooth de l'ordinateur est activé. Puis relance « clawd setup ».")
        return 1
    where = "en USB" if c.link.kind == "usb" else "en Bluetooth"
    print(f"{OK} Trouvé : {c.info.get('name')} {where} (firmware {c.info.get('fw')})")
    try:
        already = cfg.get("host_id") and await c.auth(cfg["host_id"], cfg["key"])
        if already and not ask_yes("Cet ordinateur est déjà appairé. Refaire l'appairage ?", False):
            print(f"{OK} Appairage conservé.")
        else:
            print("  Clawd affiche maintenant un code.")
            if not await pair(c, cfg):
                print(f"{KO} Appairage abandonné.")
                return 1
            await c.auth(cfg["host_id"], cfg["key"])
            print(f"{OK} Appairé ! Clawd ne répondra qu'aux ordinateurs appairés.")

        # 2. Plugin du quota
        print("\n2. Quota Claude sur 5 h.")
        if not plugin.claude_available():
            print(f"{DOT} Claude Code introuvable : barre de quota désactivée. Relance clawd setup plus tard.")
        elif plugin.is_installed():
            print(f"{OK} Plugin Claude Code « clawd » déjà installé.")
        else:
            print("  Un petit plugin Claude Code lit le quota que Claude reçoit déjà et l'écrit")
            print("  dans ~/.claude/clawd/quota.json. Pas de réseau, pas d'identifiant.")
            if ask_yes("Installer le plugin ?"):
                ok, err = plugin.install()
                print(f"{OK} Plugin installé (actif dans les nouvelles sessions Claude)." if ok
                      else f"{KO} Échec : {err}")
            else:
                print(f"{DOT} Sans plugin : pas de barre de quota.")

        # 3. Démarrage automatique
        print("\n3. Démarrage automatique.")
        if service.nix_managed():
            print(f"{OK} Géré par ta config Nix.")
            restart = True
        elif service.installed():
            print(f"{OK} Déjà installé.")
            restart = True
        elif service.kind() is None:
            print(f"{DOT} Ni systemd ni launchd ici : lance « clawd run » toi-même.")
        elif not service.executable():
            print(f"{DOT} clawd tourne depuis un dossier temporaire (nix run, nix develop) :")
            print("  installe-le d'abord, puis relance clawd setup :")
            print("    nix profile add github:alexpill/clawd#clawd")
            print("  (ou home-manager : services.clawd.enable = true)")
        elif ask_yes("Lancer Clawd tout seul à chaque ouverture de session ?"):
            await c.close()
            c = None
            ok, err = service.install()
            restart = False
            if ok:
                print(f"{OK} Service installé et démarré.")
                await welcome_via_service()
            else:
                print(f"{KO} Échec : {err}")
        else:
            print(f"{DOT} Pense à lancer « clawd run » pour que Clawd suive Claude.")

        # 4. Bienvenue
        if c:
            await c.cmd("welcome")
            await c.close()
            c = None
        print("\n🎉 C'est prêt ! Clawd suit maintenant ton Claude.")
        print("   clawd status   ce qu'il affiche et pourquoi")
        print("   clawd config   luminosité, couleur, délais\n")
        return 0
    finally:
        if c:
            await c.close()
        if restart:
            service.start()


# ── status, config, demo, reset, uninstall, doctor ──────────────────────────

async def status(_args):
    cfg = config.load()
    sessions = claude.read_sessions()
    print("Sessions Claude Code :")
    for s in sessions:
        print(f"  {s.get('status', '?'):8} {s.get('name') or s.get('cwd', '?')}")
    if not sessions:
        print("  aucune")
    q = claude.read_quota()
    print(f"Quota 5 h : {'inconnu' if q is None else f'{q} %'}")
    print(f"Appairé avec : {cfg.get('name') or 'personne (clawd setup)'}")
    st = await daemon.ask("@status")
    if st is None:
        print("Service : arrêté")
    elif st.get("connected"):
        print(f"Service : connecté à {st['name']} en {st['transport'].upper()}, affiche « {st['state']} »")
    else:
        print("Service : en marche, à la recherche de Clawd")
    return 0


SETTINGS = {
    "luminosite": "light", "light": "light",
    "couleur": "bg", "color": "bg", "bg": "bg",
    "sommeil": "sleep", "sleep": "sleep",
    "fini": "done", "done": "done",
    "quota": "quotabar", "quotabar": "quotabar",
}
LABELS = {"light": ("luminosité", "%"), "bg": ("couleur", ""), "sleep": ("sommeil sans PC", " s"),
          "done": ("« fini » pendant", " min"), "quotabar": ("barre de quota", "")}


async def configure(args):
    cfg = config.load()
    c = await open_clawd(cfg)
    if not c:
        print(f"{KO} Clawd injoignable. Lance « clawd status » pour voir pourquoi.")
        return 1
    try:
        if not args.key:
            line = (await c.cmd("get"))[-1]
            for k, v in device.parse_kv(line).items():
                label, unit = LABELS.get(k, (k, ""))
                print(f"  {label:18} {'#' + v if k == 'bg' else v}{unit}")
            print("\n  clawd config <réglage> <valeur>, réglages : luminosite, couleur, sommeil, fini, quota")
            return 0
        key = SETTINGS.get(args.key.lower())
        if not key:
            print(f"{KO} Réglage inconnu. Choix : luminosite, couleur, sommeil, fini, quota")
            return 1
        if key == "bg" and not args.value:
            return await pick_color(c)
        if not args.value:
            print(f"{KO} Il manque la valeur : clawd config {args.key} <valeur>")
            return 1
        await c.cmd(f"set {key} {args.value}")
        print(f"{OK} {LABELS[key][0]} : {args.value}")
        return 0
    except device.ClawdError as e:
        print(f"{KO} {e}")
        return 1
    finally:
        await c.close()


async def pick_color(c):
    lines = await c.cmd("mire")
    print("Clawd affiche 9 oranges numérotés. Pose-le à côté du boîtier :")
    for l in lines[:-1]:
        _, n, hexa = l.split()
        print(f"  {n}. #{hexa}")
    try:
        a = await prompt("Numéro le plus proche (ou un code #RRGGBB, Entrée pour annuler) : ")
    except Abort:
        a = ""
    if not a:
        await c.cmd(f"set bg {device.parse_kv((await c.cmd('get'))[-1])['bg']}")
        return 0
    await c.cmd(f"mire {a}" if a.isdigit() else f"set bg {a.lstrip('#')}")
    print(f"{OK} Couleur enregistrée.")
    return 0


async def demo(_args):
    c = await open_clawd(config.load())
    if not c:
        print(f"{KO} Clawd injoignable.")
        return 1
    await c.cmd("demo")
    await c.close()
    print(f"{OK} Démo lancée : les états défilent pendant une minute.")
    return 0


async def reset(_args):
    print("Réinitialiser Clawd : il oubliera tous les ordinateurs appairés et ses réglages.")
    if not ask_yes("Continuer ?", False):
        return 0
    cfg = config.load()
    c = await open_clawd(cfg, need_usb=True)
    if not c:
        print(f"{KO} Branche Clawd en USB : la réinitialisation ne se fait que par câble.")
        return 1
    try:
        await c.cmd("reset")
    except device.ClawdError as e:
        if "reinitialisation" not in str(e):
            print(f"{KO} {e}")
            return 1
    finally:
        await c.close()
    config.forget_pairing(cfg)
    print(f"{OK} Clawd est comme neuf. Lance « clawd setup » pour l'appairer à nouveau.")
    return 0


async def uninstall(_args):
    print("Désinstaller Clawd de cet ordinateur : service, plugin Claude Code et appairage.")
    if not ask_yes("Continuer ?", False):
        return 0
    cfg = config.load()
    c = await open_clawd(cfg) if cfg.get("host_id") else None
    if c:
        try:
            await c.cmd(f"forget {cfg['host_id']}")
            print(f"{OK} Clawd a oublié cet ordinateur.")
        except device.ClawdError:
            pass
        await c.close()
    ok, err = service.uninstall()
    print(f"{OK} Service retiré." if ok else f"{DOT} Service : {err}")
    plugin.uninstall()
    print(f"{OK} Plugin Claude Code retiré.")
    config.CONFIG_FILE.unlink(missing_ok=True)
    print(f"{OK} Configuration effacée.")
    return 0


async def doctor(_args):
    cfg = config.load()
    checks = [
        ("Claude Code installé", plugin.claude_available()),
        ("Sessions Claude lisibles", claude.SESSIONS_DIR.exists()),
        ("Plugin quota installé", plugin.is_installed()),
        ("Quota reçu", claude.read_quota() is not None),
        ("Appairé", bool(cfg.get("host_id"))),
        ("Démarrage automatique", service.installed()),
        ("Service en marche", service.is_active()),
    ]
    ports = device.usb_ports()
    if ports:
        checks.append(("Port USB accessible", all(os.access(p, os.R_OK | os.W_OK) for p in ports)))
    st = await daemon.ask("@status")
    checks.append(("Clawd connecté", bool(st and st.get("connected"))))
    for label, good in checks:
        print(f"  {OK if good else KO} {label}")
    hints = {
        "Appairé": "lance « clawd setup »",
        "Plugin quota installé": "relance « clawd setup » et accepte le plugin",
        "Quota reçu": "ouvre une session Claude et envoie un message",
        "Service en marche": "« clawd setup » ou « clawd run »",
        "Clawd connecté": "Clawd allumé ? Bluetooth activé ?",
        "Port USB accessible": "ajoute-toi au groupe dialout (ou uucp) puis reconnecte-toi",
    }
    for label, good in checks:
        if not good and label in hints:
            print(f"  → {label} : {hints[label]}")
    return 0


def main():
    p = argparse.ArgumentParser(prog="clawd", description="Clawd, le compagnon de bureau de Claude Code.")
    p.add_argument("--version", action="version", version=f"clawd {__version__}")
    sub = p.add_subparsers(dest="cmd", metavar="commande")
    sub.add_parser("setup", help="installation et appairage, pas à pas")
    sub.add_parser("run", help="le service en fond (lancé automatiquement)")
    sub.add_parser("status", help="ce que Clawd affiche et pourquoi")
    pc = sub.add_parser("config", help="voir ou changer les réglages")
    pc.add_argument("key", nargs="?")
    pc.add_argument("value", nargs="?")
    sub.add_parser("demo", help="fait défiler les états")
    sub.add_parser("reset", help="réinitialisation d'usine (USB seulement)")
    sub.add_parser("doctor", help="diagnostic")
    sub.add_parser("uninstall", help="tout retirer de cet ordinateur")
    args = p.parse_args()
    if args.cmd == "run":
        sys.exit(daemon.run())
    handlers = {"setup": setup, "status": status, "config": configure, "demo": demo,
                "reset": reset, "doctor": doctor, "uninstall": uninstall}
    if args.cmd not in handlers:
        p.print_help()
        sys.exit(0)
    try:
        sys.exit(asyncio.run(handlers[args.cmd](args)))
    except (KeyboardInterrupt, Abort):
        print("\nAnnulé.")
        sys.exit(130)
