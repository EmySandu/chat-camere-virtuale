import socket
import threading

from protocol import (
    Camera, PORT_BROADCAST, PREFIX_MULTICAST_CAMERE, PORT_MULTICAST,
    MSG_DISCOVER, ADRESA_BROADCAST, BUFFER_RETEA, serializeaza_lista_camere,
)


camere = {}
camere_lock = threading.Lock()
broadcast_sock = None


def adauga_camera(nume, addr, port_str):
    if not nume:
        return "EROARE: nume gol."
    if not addr.startswith(PREFIX_MULTICAST_CAMERE):
        return f"EROARE: adresa trebuie sa inceapa cu {PREFIX_MULTICAST_CAMERE}."
    try:
        port = int(port_str)
    except ValueError:
        return "EROARE: portul trebuie sa fie numeric."
    if not (1024 <= port <= 65535):
        return "EROARE: portul trebuie sa fie intre 1024 si 65535."

    with camere_lock:
        if nume in camere:
            return f"EROARE: camera '{nume}' exista deja."
        camere[nume] = Camera(nume, addr, port)

    trimite_notificare(f"ROOM_ADD {nume} {addr} {port}")
    return f"OK: camera '{nume}' adaugata ({addr}:{port})."


def sterge_camera(nume):
    with camere_lock:
        if nume not in camere:
            return f"EROARE: camera '{nume}' nu exista."
        del camere[nume]

    trimite_notificare(f"ROOM_DEL {nume}")
    return f"OK: camera '{nume}' stearsa."


def lista_camere_text():
    with camere_lock:
        if not camere:
            return "  (nicio camera)"
        return "\n".join(f"  {c}" for c in camere.values())


def trimite_notificare(text):
    try:
        broadcast_sock.sendto(text.encode("utf-8"), (ADRESA_BROADCAST, PORT_BROADCAST))
        print(f"[BROADCAST] Notificare trimisa: {text}", flush=True)
    except OSError as e:
        print(f"[BROADCAST] Eroare la trimitere notificare: {e}", flush=True)


def construieste_broadcast_sock():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.bind(("0.0.0.0", PORT_BROADCAST))
    return s


def broadcast_listener():
    print(f"[BROADCAST] Listener UDP activ pe portul {PORT_BROADCAST}.", flush=True)
    while True:
        try:
            data, addr = broadcast_sock.recvfrom(BUFFER_RETEA)
        except OSError:
            break
        text = data.decode("utf-8", errors="ignore").strip()
        if text != MSG_DISCOVER:
            continue

        with camere_lock:
            raspuns = serializeaza_lista_camere(camere)

        try:
            broadcast_sock.sendto(raspuns.encode("utf-8"), addr)
            print(f"[BROADCAST] Lista trimisa catre {addr} ({len(camere)} camere).", flush=True)
        except OSError as e:
            print(f"[BROADCAST] Eroare trimitere catre {addr}: {e}", flush=True)


HELP_TEXT = """
Comenzi disponibile:
  list                       - afiseaza camerele existente
  add <nume> <addr> <port>   - adauga camera (addr trebuie 239.10.10.X)
  del <nume>                 - sterge camera
  help                       - aceasta lista
  quit                       - opreste serverul
"""


def admin_cli():
    print(HELP_TEXT, flush=True)
    while True:
        try:
            linie = input("(admin)> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n[SERVER] Oprire ceruta.", flush=True)
            return
        if not linie:
            continue

        parti = linie.split()
        cmd = parti[0].lower()

        if cmd == "list":
            print(lista_camere_text(), flush=True)
        elif cmd == "add":
            if len(parti) != 4:
                print("EROARE: sintaxa: add <nume> <addr> <port>", flush=True)
            else:
                print(adauga_camera(parti[1], parti[2], parti[3]), flush=True)
        elif cmd == "del":
            if len(parti) != 2:
                print("EROARE: sintaxa: del <nume>", flush=True)
            else:
                print(sterge_camera(parti[1]), flush=True)
        elif cmd == "help":
            print(HELP_TEXT, flush=True)
        elif cmd == "quit":
            print("[SERVER] Oprire ceruta.", flush=True)
            return
        else:
            print(f"EROARE: comanda '{cmd}' necunoscuta. Tasteaza 'help'.", flush=True)


if __name__ == "__main__":
    camere["general"] = Camera("general", "239.10.10.1", PORT_MULTICAST)
    camere["random"] = Camera("random", "239.10.10.2", PORT_MULTICAST)

    print(f"[SERVER] Pornit cu {len(camere)} camere predefinite:", flush=True)
    print(lista_camere_text(), flush=True)

    broadcast_sock = construieste_broadcast_sock()
    threading.Thread(target=broadcast_listener, daemon=True).start()

    admin_cli()
