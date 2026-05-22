from dataclasses import dataclass


PORT_BROADCAST = 50000
PORT_MULTICAST = 50100
ADRESA_BROADCAST = "255.255.255.255"
PREFIX_MULTICAST_CAMERE = "239.10.10."

MSG_DISCOVER = "DISCOVER"
PREFIX_ROOMS = "ROOMS"
TERMINATOR_LISTA = "END"
PREFIX_ROOM_ADD = "ROOM_ADD"
PREFIX_ROOM_DEL = "ROOM_DEL"
PREFIX_CHAT = "MSG"

BUFFER_RETEA = 4096


@dataclass
class Camera:
    nume: str
    multicast_addr: str
    port: int

    def __str__(self):
        return f"{self.nume} -> {self.multicast_addr}:{self.port}"


def serializeaza_lista_camere(camere):
    linii = [f"{PREFIX_ROOMS} {len(camere)}"]
    for c in camere.values():
        linii.append(f"{c.nume} {c.multicast_addr} {c.port}")
    linii.append(TERMINATOR_LISTA)
    return "\n".join(linii)


def parseaza_lista_camere(text):
    linii = text.strip().split("\n")
    if not linii or not linii[0].startswith(PREFIX_ROOMS):
        raise ValueError(f"prima linie nu e {PREFIX_ROOMS}")

    parti_header = linii[0].split()
    if len(parti_header) != 2:
        raise ValueError("antet ROOMS invalid")
    try:
        n_camere = int(parti_header[1])
    except ValueError:
        raise ValueError("numar de camere ne-numeric")

    if len(linii) < n_camere + 2:
        raise ValueError("raspuns trunchiat")

    rezultat = {}
    for i in range(1, 1 + n_camere):
        parti = linii[i].split()
        if len(parti) != 3:
            raise ValueError(f"linie invalida: '{linii[i]}'")
        nume, addr, port_str = parti
        try:
            port = int(port_str)
        except ValueError:
            raise ValueError(f"port ne-numeric pentru '{nume}'")
        rezultat[nume] = Camera(nume, addr, port)

    if linii[1 + n_camere] != TERMINATOR_LISTA:
        raise ValueError(f"asteptam {TERMINATOR_LISTA}")

    return rezultat


def serializeaza_chat(nume_camera, expeditor, text):
    return f"{PREFIX_CHAT} {nume_camera} {expeditor} {text}"


def parseaza_chat(payload):
    parti = payload.split(" ", 3)
    if len(parti) != 4 or parti[0] != PREFIX_CHAT:
        raise ValueError(f"format chat invalid: '{payload}'")
    _, nume_camera, expeditor, mesaj = parti
    return nume_camera, expeditor, mesaj
