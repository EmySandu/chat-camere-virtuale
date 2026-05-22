# Chat cu camere virtuale

> Proiect pentru cursul **Retele de Calculatoare** — un sistem de chat multi-user cu camere virtuale, in care server-ul ruleaza in Docker, descoperirea camerelor se face prin **UDP broadcast**, iar chat-ul propriu-zis prin **UDP multicast** (cate o adresa per camera).

Implementare in **Python 3.12** folosind **doar standard library** (`socket`, `threading`, `sys`). Server-ul si clientii ruleaza in containere Docker, conectate printr-un network bridge.

---

## Cuprins

1. [Cerinte de sistem](#cerinte-de-sistem)
2. [Pornire rapida](#pornire-rapida)
3. [Comenzi disponibile](#comenzi-disponibile)
4. [Cum functioneaza](#cum-functioneaza)
5. [Protocolul](#protocolul)
6. [Structura proiectului](#structura-proiectului)
7. [Scenarii demonstrate](#scenarii-demonstrate)
8. [Troubleshooting](#troubleshooting)
9. [Concepte de retele ilustrate](#concepte-de-retele-ilustrate)

---

## Cerinte de sistem

| Componenta | Versiune / Cerinta |
|---|---|
| Docker Desktop | Orice versiune recenta (testat cu Docker 29.x) |
| `docker-compose` | v1 sau v2 (testat cu v5.1) |
| Python pe host | **Nu e necesar** — totul ruleaza in container |
| Porturi libere pe host | `50000` (broadcast), `50100` (multicast) |
| OS | Windows / macOS / Linux (testat pe Windows 11) |

Pentru utilizatorii Windows: scripturile `.bat` sunt facute pentru `cmd.exe` / PowerShell.

---

## Pornire rapida

In folderul `chat-camere-virtuale/`:

```powershell
.\start.bat
```

Asta va:
1. Construi imaginea Docker (poate dura ~30 sec prima oara).
2. Deschide o fereastra cmd pentru **server-ul cu admin CLI**.
3. Dupa 4 secunde, deschide doua ferestre cmd pentru **clientii Andreea si Alex**.

Pentru oprire:
```powershell
.\stop.bat
```

Sau, in fiecare fereastra, foloseste comanda de iesire (`quit` la server, `/quit` la client) — fereastra se inchide automat.

### Rulare manuala (fara start.bat)

In 3 ferestre separate:

```powershell
# Terminal 1 — server cu admin CLI
docker-compose run --rm --service-ports server

# Terminal 2 — client Andreea
docker-compose run --rm --service-ports client1

# Terminal 3 — client Alex
docker-compose run --rm --service-ports client2
```

---

## Comenzi disponibile

### La server (admin CLI)

| Comanda | Sintaxa | Descriere |
|---|---|---|
| `list` | `list` | Afiseaza camerele existente |
| `add` | `add <nume> <addr> <port>` | Adauga camera. Adresa trebuie sa inceapa cu `239.10.10.` |
| `del` | `del <nume>` | Sterge camera. Clientii in ea fac auto-leave |
| `help` | `help` | Lista de comenzi |
| `quit` | `quit` | Inchide serverul |

**Exemple:**
```
(admin)> list
  general -> 239.10.10.1:50100
  random -> 239.10.10.2:50100

(admin)> add jocuri 239.10.10.3 50100
OK: camera 'jocuri' adaugata (239.10.10.3:50100).

(admin)> del random
OK: camera 'random' stearsa.
```

### La client (user CLI)

Comenzi (prefix `/`):

| Comanda | Sintaxa | Descriere |
|---|---|---|
| `/list` | `/list` | Camerele din cache local (cu marker pentru cea curenta) |
| `/join` | `/join <nume>` | Alaturare camera. Auto-leave din cea curenta daca esti undeva |
| `/leave` | `/leave` | Parasire camera curenta |
| `/help` | `/help` | Lista de comenzi |
| `/quit` | `/quit` | Iesire (face IGMP leave inainte) |

**Orice text NU incepe cu `/`** = mesaj de chat trimis in camera curenta.

**Exemple:**
```
(Andreea)> /list
  general -> 239.10.10.1:50100
  random -> 239.10.10.2:50100

(Andreea)> /join general
OK: te-ai alaturat camerei 'general' (239.10.10.1:50100).

(Andreea)> Salut Alex!
[general] Alex: Salut Andreea!     ← raspuns primit de la Alex

(Andreea)> /quit
```

---

## Cum functioneaza

### Arhitectura globala

```
       Docker bridge network (chat_net)
   +-----------------------------------------+
   |                                         |
   |   +----------+                          |
   |   |  server  | <-- admin CLI (stdin)    |
   |   +----------+                          |
   |       ^                                 |
   |       | UDP broadcast :50000            |
   |       | (DISCOVER + ROOM_ADD/DEL)       |
   |       v                                 |
   |   +----------+    +----------+          |
   |   | client1  |    | client2  |          |
   |   | Andreea  |    |   Alex   |          |
   |   +----------+    +----------+          |
   |       |  ^  multicast :50100  |  ^      |
   |       |  +----- 239.10.10.X --+  |      |
   |       v                          v      |
   |    (chat-ul intre clienti, server-ul    |
   |     NU vede aceste mesaje)              |
   +-----------------------------------------+
```

### Doua mecanisme UDP cu roluri distincte

**Broadcast (`255.255.255.255:50000`) — "control plane"**
- Clientul trimite `DISCOVER` la pornire pentru a obtine lista camerelor.
- Server-ul raspunde direct (unicast) catre clientul-sursa.
- La modificarea listei pe server, acesta broadcasteaza `ROOM_ADD` sau `ROOM_DEL`; clientii isi actualizeaza cache-ul automat.

**Multicast (`239.10.10.X:50100`) — "data plane"**
- Fiecare camera are propria adresa multicast (X = 1, 2, 3, ...).
- Clientul face `IP_ADD_MEMBERSHIP` cand intra in camera si `IP_DROP_MEMBERSHIP` la iesire.
- Mesajele de chat sunt trimise/primite direct intre clienti — server-ul nu intervine.

### Threading

| Componenta | Thread 1 (main) | Thread 2 (daemon) | Thread 3 (daemon) |
|---|---|---|---|
| Server | Admin CLI (stdin) | Broadcast listener (recvfrom) | — |
| Client | User CLI (stdin) | Discovery listener (recvfrom) | Chat listener (recvfrom) |

Accesul concurent la `camere` (server) si `camere_locale` + `camera_curenta` (client) este protejat de `threading.Lock`.

---

## Protocolul

Toate mesajele sunt **text UTF-8, line-oriented, space-separated**.

### Broadcast — discovery & notificari

| Mesaj | Directie | Format |
|---|---|---|
| Cerere lista | Client → server (broadcast) | `DISCOVER` |
| Raspuns lista | Server → client (unicast) | `ROOMS <n>\n<nume1> <addr1> <port1>\n...\nEND` |
| Camera adaugata | Server → broadcast | `ROOM_ADD <nume> <addr> <port>` |
| Camera stearsa | Server → broadcast | `ROOM_DEL <nume>` |

### Multicast — chat

| Mesaj | Directie | Format |
|---|---|---|
| Mesaj chat | Client → grup multicast | `MSG <camera> <expeditor> <text>` |

Exemplu pe sarma:
```
MSG general Andreea Salut tuturor!
```

### Erori

Raspunsurile incep cu `OK:` (succes) sau `EROARE:` (fail). Validarile locale (mesaj gol, camera nealeasa, comanda necunoscuta) sunt afisate cu prefix `EROARE:`.

---

## Structura proiectului

```
chat-camere-virtuale/
├── server.py                          # admin CLI + broadcast listener + notificator
├── client.py                          # discovery + chat multicast + listener daemons
├── protocol.py                        # constante + dataclass Camera + serialize/parse
├── Dockerfile                         # python:3.12-slim, copy code, default CMD
├── docker-compose.yml                 # server + client1 (Andreea) + client2 (Alex)
├── start.bat                          # deschide 3 ferestre cmd cu fiecare serviciu
├── stop.bat                           # docker-compose down --remove-orphans
├── README.md                          # acest fisier
├── 23-chat-cu-camere-virtuale.md      # specificatia originala (cerintele profesorului)
└── .gitignore                         # ignora __pycache__, .venv, etc.
```

---

## Scenarii demonstrate

Conform spec-ului, urmatoarele scenarii sunt demonstrabile in 2-3 minute:

1. **Pornire server in Docker** — `start.bat` ridica server-ul.
2. **Pornire 2 clienti** — Andreea si Alex (acelasi `start.bat`).
3. **Descoperire prin broadcast** — `/list` la fiecare client arata `general` si `random`.
4. **Alaturare aceeasi camera** — `/join general` la ambii.
5. **Trimitere/receptie multicast** — Andreea si Alex isi scriu, ambii vad.
6. **Mutare in alta camera, izolare mesaje** — Andreea `/join random`, mesajele lui Alex (in general) nu mai ajung la ea.
7. **Add camera live** — server: `add jocuri 239.10.10.3 50100`. Clientii afiseaza `[ANUNT] Camera noua: ...`.
8. **Del camera live + auto-leave** — server: `del random` (Andreea e in ea!). Andreea vede `[ANUNT] Camera in care erai a fost stearsa. Te-am scos automat.`.

---

## Troubleshooting

| Simptom | Cauza probabila | Solutie |
|---|---|---|
| Build esueaza la `docker-compose build` | Docker Desktop nu ruleaza | Porneste Docker Desktop, asteapta balena alba in tray |
| Codul nou nu se reflecta dupa restart | Imaginea e in cache | `start.bat` forteaza rebuild implicit. Daca rulezi manual, foloseste `docker-compose build` explicit |
| Clientii primesc "Timeout - serverul nu a raspuns" | Server-ul nu e ridicat sau nu poate primi broadcast | Verifica ca server-ul afiseaza `[BROADCAST] Listener UDP activ pe portul 50000` |
| Mesajele multicast nu ajung intre clienti | Firewall Windows blocheaza, sau clientii nu sunt in aceeasi camera | Verifica `/list` cu marker, dezactiveaza temporar firewall Docker |
| `address already in use` la pornire | Container vechi inca ruleaza | `.\stop.bat` apoi reporneste |
| Containere "stuck" dupa CTRL+C | --rm n-a apucat sa curate | `docker-compose down --remove-orphans` |

---

## Concepte de retele ilustrate

| Concept | Unde apare in cod |
|---|---|
| **UDP socket** (`SOCK_DGRAM`) | `server.py` si `client.py`, ambele tipuri de socket |
| **Broadcast** (`SO_BROADCAST` + `255.255.255.255`) | `construieste_broadcast_sock()` in server, `construieste_discovery_socket()` in client |
| **Multicast cu IGMP** (`IP_ADD_MEMBERSHIP` / `IP_DROP_MEMBERSHIP`) | `_intra_in_grup()` si `_iese_din_grup()` in client |
| **Adrese multicast admin-scoped** (`239.x.x.x`) | `PREFIX_MULTICAST_CAMERE = "239.10.10."` in protocol.py |
| **Reutilizare port** (`SO_REUSEADDR`) | Toate socket-urile UDP create |
| **Concurenta cu threading** + `Lock` | `camere_lock`, `camere_lock`, `stare_lock` |
| **Protocol text line-oriented** | `protocol.py` cu serializare/deserializare |
| **Dockerizare** cu network bridge | `Dockerfile` + `docker-compose.yml` |
| **Filtrarea ecoului propriu** (multicast loopback) | Filtru `expeditor == nume_user` in `listener_chat` |

---

## Despre proiect

- **Curs**: Retele de Calculatoare
- **Tema**: 23 — Chat cu camere virtuale
- **Limbaj**: Python 3.12, standard library
- **Container**: `python:3.12-slim`
- **Specificatia originala**: [`23-chat-cu-camere-virtuale.md`](23-chat-cu-camere-virtuale.md) — cerintele complete date de profesor
