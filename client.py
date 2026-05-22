import socket
import sys
import threading
import time

from protocol import (
    Camera, PORT_BROADCAST, PORT_MULTICAST, ADRESA_BROADCAST,
    MSG_DISCOVER, PREFIX_ROOMS, PREFIX_ROOM_ADD, PREFIX_ROOM_DEL,
    BUFFER_RETEA, parseaza_lista_camere, serializeaza_chat, parseaza_chat,
)


TIMEOUT_DISCOVER = 3.0

nume_user = sys.argv[1] if len(sys.argv) > 1 else "Anonim"

camere_locale = {}
camere_lock = threading.Lock()

camera_curenta = None
stare_lock = threading.Lock()

discovery_sock = None
chat_sock = None


def construieste_discovery_socket():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.bind(("0.0.0.0", PORT_BROADCAST))
    return s


def construieste_chat_socket():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", PORT_MULTICAST))
    return s


def intra_in_grup(cam):
    mreq = socket.inet_aton(cam.multicast_addr) + socket.inet_aton("0.0.0.0")
    chat_sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)


def iese_din_grup(cam):
    mreq = socket.inet_aton(cam.multicast_addr) + socket.inet_aton("0.0.0.0")
    try:
        chat_sock.setsockopt(socket.IPPROTO_IP, socket.IP_DROP_MEMBERSHIP, mreq)
    except OSError:
        pass


def discover_initial():
    discovery_sock.sendto(MSG_DISCOVER.encode("utf-8"),
                          (ADRESA_BROADCAST, PORT_BROADCAST))
    print(f"[{nume_user}] DISCOVER trimis catre {ADRESA_BROADCAST}:{PORT_BROADCAST}.",
          flush=True)

    deadline = time.time() + TIMEOUT_DISCOVER
    discovery_sock.settimeout(0.5)
    while time.time() < deadline:
        try:
            data, addr = discovery_sock.recvfrom(BUFFER_RETEA)
        except socket.timeout:
            continue
        text = data.decode("utf-8", errors="ignore")
        if text.strip() == MSG_DISCOVER:
            continue
        if not text.startswith(PREFIX_ROOMS):
            continue
        try:
            camere_primite = parseaza_lista_camere(text)
        except ValueError as e:
            print(f"[{nume_user}] Raspuns invalid: {e}", flush=True)
            continue

        with camere_lock:
            camere_locale.clear()
            camere_locale.update(camere_primite)

        print(f"[{nume_user}] Lista primita ({len(camere_primite)} camere) de la {addr}:",
              flush=True)
        afiseaza_lista_locala()
        return

    print(f"[{nume_user}] Timeout - serverul nu a raspuns in {TIMEOUT_DISCOVER}s.",
          flush=True)


def listener_descoperire():
    discovery_sock.settimeout(None)
    while True:
        try:
            data, _ = discovery_sock.recvfrom(BUFFER_RETEA)
        except OSError:
            break
        text = data.decode("utf-8", errors="ignore").strip()

        if text == MSG_DISCOVER:
            continue
        if text.startswith(PREFIX_ROOMS):
            continue

        if text.startswith(PREFIX_ROOM_ADD):
            proceseaza_room_add(text)
        elif text.startswith(PREFIX_ROOM_DEL):
            proceseaza_room_del(text)


def proceseaza_room_add(text):
    parti = text.split()
    if len(parti) != 4:
        return
    _, nume, addr, port_str = parti
    try:
        port = int(port_str)
    except ValueError:
        return
    with camere_lock:
        camere_locale[nume] = Camera(nume, addr, port)
    afiseaza_inline(f"[ANUNT] Camera noua: {nume} -> {addr}:{port}")


def proceseaza_room_del(text):
    global camera_curenta
    parti = text.split()
    if len(parti) != 2:
        return
    _, nume = parti

    with camere_lock:
        existase = nume in camere_locale
        if existase:
            del camere_locale[nume]

    if not existase:
        return

    iesit_din_curenta = False
    with stare_lock:
        if camera_curenta and camera_curenta.nume == nume:
            iese_din_grup(camera_curenta)
            camera_curenta = None
            iesit_din_curenta = True

    if iesit_din_curenta:
        afiseaza_inline(
            f"[ANUNT] Camera in care erai ('{nume}') a fost stearsa. "
            "Te-am scos automat."
        )
    else:
        afiseaza_inline(f"[ANUNT] Camera stearsa: {nume}")


def listener_chat():
    chat_sock.settimeout(None)
    while True:
        try:
            data, _ = chat_sock.recvfrom(BUFFER_RETEA)
        except OSError:
            break
        payload = data.decode("utf-8", errors="ignore").strip()
        try:
            nume_camera, expeditor, mesaj = parseaza_chat(payload)
        except ValueError:
            continue

        if expeditor == nume_user:
            continue

        with stare_lock:
            cur = camera_curenta
        if cur is None or cur.nume != nume_camera:
            continue

        afiseaza_inline(f"[{nume_camera}] {expeditor}: {mesaj}")


def do_join(nume_camera):
    global camera_curenta
    with camere_lock:
        cam = camere_locale.get(nume_camera)
    if cam is None:
        print(f"EROARE: camera '{nume_camera}' nu exista in cache. Foloseste /list.",
              flush=True)
        return

    with stare_lock:
        if camera_curenta and camera_curenta.nume == nume_camera:
            print(f"Esti deja in '{nume_camera}'.", flush=True)
            return
        if camera_curenta is not None:
            iese_din_grup(camera_curenta)
            print(f"OK: ai parasit '{camera_curenta.nume}'.", flush=True)
        intra_in_grup(cam)
        camera_curenta = cam
    print(f"OK: te-ai alaturat camerei '{cam.nume}' ({cam.multicast_addr}:{cam.port}).",
          flush=True)


def do_leave():
    global camera_curenta
    with stare_lock:
        if camera_curenta is None:
            print("EROARE: nu esti in nicio camera.", flush=True)
            return
        iese_din_grup(camera_curenta)
        print(f"OK: ai parasit '{camera_curenta.nume}'.", flush=True)
        camera_curenta = None


def do_send(text):
    if not text.strip():
        print("EROARE: mesaj gol.", flush=True)
        return
    with stare_lock:
        cur = camera_curenta
    if cur is None:
        print("EROARE: nu esti in nicio camera. Foloseste /join <nume>.", flush=True)
        return
    payload = serializeaza_chat(cur.nume, nume_user, text)
    try:
        chat_sock.sendto(payload.encode("utf-8"), (cur.multicast_addr, cur.port))
    except OSError as e:
        print(f"EROARE: trimitere esuata: {e}", flush=True)


def afiseaza_lista_locala():
    with camere_lock:
        if not camere_locale:
            print("  (nicio camera in cache local)", flush=True)
            return
        for c in camere_locale.values():
            marker = "  <- esti aici" if (camera_curenta and camera_curenta.nume == c.nume) else ""
            print(f"  {c}{marker}", flush=True)


def afiseaza_inline(text):
    print(f"\n{text}\n({nume_user})> ", end="", flush=True)


HELP_TEXT = """
Comenzi (incep cu /):
  /list             - camerele cunoscute (cu marker pentru cea curenta)
  /join <nume>      - intra in camera (auto-leave din cea curenta daca esti deja undeva)
  /leave            - parasire camera curenta
  /help             - aceasta lista
  /quit             - iesire

Orice text NU incepe cu / e trimis ca mesaj in camera curenta.
"""


def user_cli():
    print(HELP_TEXT, flush=True)
    while True:
        try:
            linie = input(f"({nume_user})> ")
        except (EOFError, KeyboardInterrupt):
            print(f"\n[{nume_user}] Iesire.", flush=True)
            return
        if not linie.strip():
            continue

        if not linie.startswith("/"):
            do_send(linie)
            continue

        parti = linie.split()
        cmd = parti[0].lower()

        if cmd == "/list":
            afiseaza_lista_locala()
        elif cmd == "/join":
            if len(parti) != 2:
                print("EROARE: sintaxa: /join <nume>", flush=True)
            else:
                do_join(parti[1])
        elif cmd == "/leave":
            do_leave()
        elif cmd == "/help":
            print(HELP_TEXT, flush=True)
        elif cmd == "/quit":
            with stare_lock:
                if camera_curenta is not None:
                    iese_din_grup(camera_curenta)
            return
        else:
            print(f"EROARE: comanda '{cmd}' necunoscuta. Tasteaza /help.", flush=True)


if __name__ == "__main__":
    discovery_sock = construieste_discovery_socket()
    chat_sock = construieste_chat_socket()

    discover_initial()

    threading.Thread(target=listener_descoperire, daemon=True).start()
    threading.Thread(target=listener_chat, daemon=True).start()

    user_cli()
