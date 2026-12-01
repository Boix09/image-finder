"""Ouvre un acces public vers Image Finder (page web locale).

Usage :
    python tunnel.py                 # Cloudflare, puis serveo si Cloudflare refuse
    python tunnel.py --driver serveo # force serveo
    python tunnel.py --driver cloudflare
    python tunnel.py --port 8490

Le mot de passe HTTP Basic reste obligatoire : le tunnel ne fait que rendre
l'interface joignable depuis l'exterieur.

Ctrl+C ferme le tunnel.
"""

from __future__ import annotations

import argparse
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
URL_FILE = HERE / "guide" / "tunnel-url.txt"

URL_PATTERNS = (
    re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.IGNORECASE),
    re.compile(
        r"https://[a-z0-9-]+\.serveousercontent\.com", re.IGNORECASE
    ),
    re.compile(r"https://[a-z0-9-]+\.pinggy-free\.link", re.IGNORECASE),
)


def local_up(port: int, timeout: float = 3.0) -> bool:
    """L'application repond-elle en local ? (401 = mot de passe actif, ok)."""
    request = urllib.request.Request(f"http://127.0.0.1:{port}/healthz")
    try:
        with urllib.request.urlopen(request, timeout=timeout):
            return True
    except urllib.error.HTTPError as exc:
        return exc.code in (200, 401, 403)
    except (urllib.error.URLError, socket.timeout, ConnectionError):
        return False


def watch(process: subprocess.Popen, seconds: int) -> str | None:
    """Lit la sortie du tunnel jusqu'a trouver une URL publique."""
    deadline = time.time() + seconds
    output = []
    while time.time() < deadline:
        line = process.stdout.readline() if process.stdout else ""
        if not line:
            if process.poll() is not None:
                break
            time.sleep(0.2)
            continue
        output.append(line.rstrip())
        print("   " + line.rstrip()[:160])
        for pattern in URL_PATTERNS:
            match = pattern.search(line)
            if match:
                return match.group(0).rstrip(".,")
    tail = "\n".join(output[-4:])
    if "429" in tail or "Tunnelstore" in tail:
        print("   Cloudflare refuse la creation d'un tunnel rapide (quota).")
    return None


def start_cloudflare(port: int) -> tuple[subprocess.Popen | None, str | None]:
    binary = shutil.which("cloudflared") or r"C:\Program Files (x86)\cloudflared\cloudflared.exe"
    if not Path(binary).exists():
        print("  cloudflared absent")
        return None, None
    process = subprocess.Popen(
        [binary, "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    return process, watch(process, 30)


def start_serveo(port: int) -> tuple[subprocess.Popen | None, str | None]:
    ssh = shutil.which("ssh")
    if not ssh:
        print("  ssh absent (installez Git pour Windows)")
        return None, None
    process = subprocess.Popen(
        [
            ssh,
            "-o",
            "StrictHostKeyChecking=no",
            "-o",
            "ServerAliveInterval=30",
            "-R",
            f"80:localhost:{port}",
            "serveo.net",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    return process, watch(process, 30)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Acces public a Image Finder")
    parser.add_argument("--port", type=int, default=8420)
    parser.add_argument(
        "--driver",
        choices=["auto", "cloudflare", "serveo"],
        default="auto",
        help="auto : Cloudflare puis serveo (defaut)",
    )
    args = parser.parse_args(argv)

    try:
        sys.stdout.reconfigure(line_buffering=True)  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass

    if not local_up(args.port):
        print(
            f"Rien ne repond sur http://127.0.0.1:{args.port}/.\n"
            "Lancez d'abord l'interface : python web_app.py --password \"votre-mot-de-passe\""
        )
        return 2

    drivers = {
        "cloudflare": start_cloudflare,
        "serveo": start_serveo,
    }
    order = (
        ["cloudflare", "serveo"] if args.driver == "auto" else [args.driver]
    )

    print(f"Ouverture du tunnel vers http://127.0.0.1:{args.port}/ ...")
    process = None
    url = None
    for name in order:
        print(f"\n[{name}]")
        process, url = drivers[name](args.port)
        if url:
            break
        if process is not None:
            process.terminate()
            process = None
        print(f"  {name} : echec, essai du suivant" if name != order[-1] else f"  {name} : echec")

    if not url or process is None:
        print(
            "\nAucun tunnel n'a pu etre ouvert.\n"
            "Solutions : reessayer plus tard, ou utiliser Tailscale "
            "(voir ACCES_TELEPHONE.md)."
        )
        return 1

    URL_FILE.parent.mkdir(parents=True, exist_ok=True)
    URL_FILE.write_text(url + "\n", encoding="utf-8")

    print("\n" + "=" * 60)
    print("  Adresse publique : " + url)
    print("  Utilisateur      : imagefinder")
    print("  Mot de passe     : celui de l'application")
    print("  (la page d'avertissement du tunnel se ferme en un clic)")
    print("  Ctrl+C pour fermer le tunnel")
    print("=" * 60 + "\n")

    try:
        while process.poll() is None:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nFermeture du tunnel.")
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
