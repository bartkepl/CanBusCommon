"""
KATALOG KONTROLI — specyfikacja testu zgodnosci.

To jest jedno zrodlo prawdy dla trzech rzeczy naraz:

  * program           — runner wykonuje wylacznie kontrole obecne w katalogu,
                        a kazdy emitowany wynik musi miec tu swoj wpis;
  * manual testow     — docs/conformance-tests.md powstaje z tego katalogu
                        (canconf catalog --update), wiec opis procedury nie
                        moze sie rozjechac z tym, co program robi;
  * raport            — tytul, uzasadnienie i odsylacze do standardu biora sie
                        stad, nie z literalow rozsianych po suitach.

TRESC POLA `title`, `rationale` I `criterion` JEST TRESCIA DOKUMENTACJI: idzie
wprost do manuala testow i do raportu, wiec pisana jest pelna polszczyzna, tak
jak docs/*.md. Komentarze i nazwy w kodzie pozostaja bez znakow diakrytycznych,
zgodnie z reszta zrodel tego repozytorium.

Uklad identyfikatora:  <GRUPA>-<nnn>

    ID   ramka identyfikacyjna, profil, zgodnosc z rejestrami
    CAP  bitmapa CAPABILITIES i jej pokrycie w rzeczywistosci
    CMD  komendy uniwersalne: obecnosc i postac odpowiedzi
    PAR  parametry konfiguracyjne
    SEN  czujniki i odczyty czujnikow
    CHN  kanaly telemetrii i READ_AVG
    ERR  kody bledow, bajty zabezpieczajace, numery wycofane
    STR  transport segmentowany (STREAM)
    ADR  adresacja i konflikt adresow
    TLM  telemetria rozglaszana cyklicznie
    EVT  zdarzenia asynchroniczne
    SYN  wspolna os czasu i wzorzec czasu (od rewizji 2.1)
    TIM  pomiary czasu (bez kryterium — standard ich nie okresla)
    WR   kontrole zmieniajace stan, z przywroceniem
    DIS  kontrole nieodwracalne

Numer raz nadany kontroli nie zmienia znaczenia — ta sama zasada, ktora
obowiazuje numery w samym protokole. Raporty archiwalne musza pozostac
czytelne, a porownanie dwoch wersji firmware opiera sie na identyfikatorze.
"""
from __future__ import annotations

from dataclasses import dataclass

from .verdict import Level


@dataclass(frozen=True)
class Check:
    id: str
    title: str
    group: str
    level: Level
    refs: tuple = ()          # odsylacze do standardu
    rationale: str = ""       # po co ta kontrola istnieje
    criterion: str = ""       # kryterium zaliczenia, jednym zdaniem


GROUPS = {
    "ID": "Ramka identyfikacyjna i profil",
    "CAP": "Bitmapa CAPABILITIES",
    "CMD": "Komendy uniwersalne",
    "PAR": "Parametry konfiguracyjne",
    "SEN": "Czujniki",
    "CHN": "Kanały telemetrii",
    "ERR": "Kody błędów i bajty zabezpieczające",
    "STR": "Transport segmentowany",
    "ADR": "Adresacja",
    "TLM": "Telemetria",
    "EVT": "Zdarzenia",
    "SYN": "Wspólna oś czasu",
    "TIM": "Czasy",
    "WR": "Zapisy z przywróceniem",
    "CAL": "Kalibracja torów (CAL_POINT, rewizja 2.2)",
    "DIS": "Operacje nieodwracalne",
}

GROUP_ORDER = list(GROUPS)


def _c(id, title, level, refs=(), rationale="", criterion=""):
    return Check(id=id, title=title, group=id.split("-")[0], level=level,
                 refs=tuple(refs), rationale=rationale, criterion=criterion)


# --------------------------------------------------------------------------- #
#  ID — ramka identyfikacyjna
# --------------------------------------------------------------------------- #
_ID = [
    _c("ID-001", "GET_INFO odpowiada, a transfer jest kompletny", Level.READONLY,
       ["common.yaml: universal_opcodes/GET_INFO", "docs/profile.md"],
       "Ramka identyfikacyjna jest jedyną drogą, którą host poznaje węzeł. Bez "
       "niej każda dalsza interpretacja ramek jest zgadywaniem.",
       "Odpowiedzią jest transfer STREAM złożony ze wszystkich segmentów."),
    _c("ID-002", "Długość ramki identyfikacyjnej odpowiada znanemu profilowi",
       Level.READONLY, ["docs/profile.md#ramka-identyfikacyjna"],
       "Profil rozpoznaje się po długości transferu. Długość spoza zbioru "
       "{4, 21, 28} nie daje się przypisać do żadnej tablicy znaczeń.",
       "Długość złożonego transferu wynosi 4, 21 albo 28 bajtów."),
    _c("ID-003", "Węzeł profilu 2 zwraca 28 bajtów", Level.READONLY,
       ["CONFORMANCE.md", "docs/profile.md"],
       "Transfer 28-bajtowy, któremu zabrakło segmentu, daje 21 bajtów — "
       "wartość nieodróżnialną od poprawnej odpowiedzi profilu 1. Węzeł "
       "profilu 2 zostałby wtedy uznany za starszy, a host użyłby wobec niego "
       "niewłaściwej tablicy znaczeń.",
       "Gdy węzeł zgłasza profil 2 albo obsługuje komendy wprowadzone we "
       "wspólnej bazie, transfer ma dokładnie 28 bajtów."),
    _c("ID-004", "PROTO_VERSION zgodne z wersją układu identyfikatora",
       Level.READONLY,
       ["common.yaml: meta.proto_version", "common.yaml: info_layout"],
       "Różna wersja układu identyfikatora oznacza, że pola FUNC, NODE, OBJ "
       "i ARG mogą znaczyć co innego — dekodowanie całego ruchu byłoby błędne.",
       "Bajt 0 ramki równa się meta.proto_version ze wspólnej bazy."),
    _c("ID-005", "PROFILE_VERSION zgodne z długością transferu", Level.READONLY,
       ["docs/profile.md"],
       "Dwa niezależne źródła tej samej informacji. Rozbieżność oznacza, że "
       "jedno z nich kłamie, a host nie ma jak rozstrzygnąć które.",
       "PROFILE_VERSION równe 2 wtedy i tylko wtedy, gdy transfer ma 28 bajtów."),
    _c("ID-006", "Pole NODE równa się adresowi, pod którym węzeł odpowiedział",
       Level.READONLY, ["common.yaml: info_layout/NODE"],
       "Węzeł zgłaszający inny adres niż ten, pod którym odpowiada, rozjeżdża "
       "ewidencję egzemplarzy i uniemożliwia wykrycie konfliktu adresów.",
       "Bajt 3 ramki równa się adresowi z zapytania."),
    _c("ID-007", "DEVICE_TYPE występuje w rejestrze typów urządzeń",
       Level.READONLY, ["registry/device_types.yaml", "CONFORMANCE.md"],
       "DEVICE_TYPE jest kluczem, po którym host wybiera tablice parametrów, "
       "opcode'ów i zdarzeń specyficznych dla urządzenia. Numer spoza rejestru "
       "sprawia, że host nie ma czego wybrać.",
       "Wartość z offsetu 21 jest zarejestrowana i nie jest 0x0000 ani 0xFFFF."),
    _c("ID-008", "Adres węzła mieści się w zakresie przydzielonym jego typowi",
       Level.READONLY, ["registry/node_addresses.yaml", "ADDRESS_PLAN.md"],
       "Zakresy adresów są rozłączne per typ urządzenia. Węzeł poza swoim "
       "zakresem prędzej czy później zderzy się z innym typem.",
       "Adres należy do przedziału przypisanego zgłoszonemu DEVICE_TYPE."),
    _c("ID-009", "UID jest niezerowy i nie składa się z samych 0xFF",
       Level.READONLY, ["common.yaml: info_layout/UID", "CONFORMANCE.md"],
       "UID identyfikuje fizyczny egzemplarz niezależnie od NODE_ID — to "
       "jedyny pewny sposób sprawdzenia, że flashujemy właściwą płytkę. Same "
       "zera albo same jedynki oznaczają, że pole nie zostało wypełnione.",
       "Dwanaście bajtów UID nie jest w całości zerami ani w całości 0xFF."),
    _c("ID-010", "Dwa kolejne odczyty GET_INFO zwracają identyczne dane",
       Level.READONLY,
       ["CONFORMANCE.md", "docs/walidacja.md#usterki-wykryte-podczas-migracji"],
       "Bufor niewyzerowany przed wypełnieniem przenosi na magistralę "
       "zawartość przypadkową, która zmienia się między wywołaniami. "
       "Powtórzony odczyt ujawnia to bez zaglądania do kodu.",
       "Oba transfery dają bajt w bajt ten sam bufor."),
    _c("ID-011", "Ramka identyfikacyjna nadana jako poprawny ciąg segmentów",
       Level.READONLY, ["docs/telemetria.md#stream-transfery-segmentowane"],
       "28 bajtów nie mieści się w jednej ramce CAN, więc GET_INFO jest zawsze "
       "próbką jakości segmentacji na danym węźle.",
       "Indeksy segmentów tworzą ciąg od zera, ostatni ma ustawiony bit 7."),
    _c("ID-012", "Obraz nie jest zbudowany w konfiguracji Debug", Level.READONLY,
       ["common.yaml: info_build_flags"],
       "Build Debug nie jest przeznaczony do zastosowań docelowych. Standard go "
       "nie zakazuje, ale zgłasza flagą, żeby dało się to zauważyć.",
       "Bit 0 pola BUILD_FLAGS jest wyzerowany."),
    _c("ID-013", "Adres węzła nie pochodzi z puli stanowiska testowego",
       Level.READONLY, ["registry/node_addresses.yaml", "ADDRESS_PLAN.md"],
       "Pula 0xC0–0xFD nie daje gwarancji unikalności. Węzeł instalacji "
       "docelowej z takim adresem jest bombą z opóźnionym zapłonem.",
       "Adres leży poza przedziałem 0xC0–0xFD."),
]

# --------------------------------------------------------------------------- #
#  CAP — capabilities
# --------------------------------------------------------------------------- #
_CAP = [
    _c("CAP-001", "GET_CAPABILITIES zwraca bitmapę u32", Level.READONLY,
       ["common.yaml: universal_opcodes/GET_CAPABILITIES"],
       "Host generyczny konfiguruje się wyłącznie na podstawie tej bitmapy.",
       "Odpowiedź niesie 4 bajty po bajcie statusu."),
    _c("CAP-002", "CAPABILITIES z GET_INFO równe odpowiedzi GET_CAPABILITIES",
       Level.READONLY, ["docs/profile.md#bitmapa-capabilities"],
       "Ta sama informacja jest dostępna dwiema drogami. Rozbieżność znaczy, "
       "że jedna z nich pochodzi z nieaktualnego miejsca w kodzie.",
       "Obie wartości u32 są identyczne."),
    _c("CAP-003", "Bitmapa nie ustawia bitów spoza zdefiniowanego zakresu",
       Level.READONLY, ["common.yaml: capabilities"],
       "Bit spoza zakresu oznacza albo pomyłkę, albo węzeł nowszy od standardu, "
       "według którego go badamy. Obie sytuacje host musi zauważyć.",
       "Ustawione są wyłącznie bity zdefiniowane w common.yaml."),
    _c("CAP-010", "Zadeklarowane capability ma pokrycie w komendach",
       Level.READONLY,
       ["CONFORMANCE.md", "docs/profile.md#bitmapa-capabilities"],
       "CAPABILITIES zgłaszające więcej, niż węzeł potrafi, jest gorsze od "
       "niezgłaszania niczego: host generyczny buduje na tej deklaracji swoją "
       "konfigurację i dowiaduje się o kłamstwie dopiero przy użyciu.",
       "Dla każdego zgłoszonego bitu odpowiadająca mu komenda nie zwraca "
       "ERR_UNKNOWN_CMD."),
    _c("CAP-011", "Komenda obecna jest zgłoszona w CAPABILITIES", Level.READONLY,
       ["CONFORMANCE.md"],
       "Druga połowa tego samego wymagania: CAPABILITIES ma zgłaszać dokładnie "
       "to, co zaimplementowane. Funkcja działająca, lecz niezgłoszona, jest "
       "dla hosta generycznego nieistniejąca.",
       "Każda komenda, która odpowiada inaczej niż ERR_UNKNOWN_CMD, ma "
       "ustawiony swój bit capability."),
]

# --------------------------------------------------------------------------- #
#  CMD — komendy uniwersalne
# --------------------------------------------------------------------------- #
_CMD = [
    _c("CMD-001", "PING odpowiada statusem OK", Level.READONLY,
       ["common.yaml: universal_opcodes/PING"],
       "Najprostsza komenda protokołu i podstawa detekcji obecności węzła.",
       "Odpowiedź RESPONSE z bajtem statusu 0x00."),
    _c("CMD-002", "Odpowiedź niesie poprawne pola identyfikatora", Level.READONLY,
       ["common.yaml: id_layout", "docs/model.md"],
       "Host dopasowuje odpowiedź do żądania po polach OBJ i ARG. Węzeł, który "
       "ich nie odsyła, uniemożliwia zrównoleglenie zapytań i myli odpowiedzi "
       "między sobą.",
       "FUNC równe RESPONSE, NODE równe adresowi węzła, OBJ i ARG powtarzają "
       "żądanie."),
    _c("CMD-003", "Mapa obsługiwanych komend uniwersalnych", Level.READONLY,
       ["registry/opcode_ranges.yaml"],
       "Skan całego zakresu 0x00–0x1F pustym ładunkiem daje obraz tego, co "
       "węzeł faktycznie obsługuje, bez wiedzy o jego typie. Pusty ładunek jest "
       "bezpieczny: komendy chronione bajtem zabezpieczającym odrzucają go, "
       "a komendy zapisu odrzucają brak danych.",
       "Pomiar bez kryterium — mapa trafia do raportu."),
    _c("CMD-004", "Komendy obowiązkowe są obecne", Level.READONLY,
       ["CONFORMANCE.md", "docs/komendy.md"],
       "PING, GET_INFO, GET_STATUS, READ_PARAM i GET_CAPABILITIES muszą działać "
       "na każdym węźle — na nich opiera się host, który nie zna typu "
       "urządzenia.",
       "Żadna z komend obowiązkowych nie zwraca ERR_UNKNOWN_CMD."),
    _c("CMD-005", "GET_STATUS zwraca dokładnie 7 bajtów w jednej ramce",
       Level.READONLY,
       ["CONFORMANCE.md", "docs/status.md", "common.yaml: status_layout"],
       "Własność zamrożona: status musi być odczytywalny jednym zapytaniem, bez "
       "składania segmentów. Rozszerzenia idą przez GET_STATUS_EXT.",
       "RESPONSE o DLC 8: bajt statusu i dokładnie 7 bajtów układu."),
    _c("CMD-006", "Status jest wewnętrznie spójny", Level.READONLY,
       ["docs/status.md", "common.yaml: status_layout"],
       "Bitmapy i licznik opisują ten sam stan z trzech stron. Sprzeczność "
       "między nimi wykrywa błąd w firmware bez wiedzy o tym, jakie czujniki "
       "węzeł w ogóle ma.",
       "NHEALTHY nie przekracza liczby bitów PRESENT; flagi SENSORS_OK "
       "i NO_SENSORS zgadzają się z NHEALTHY; SENSOR_FAULT zgadza się "
       "z bitmapą FAULT; PRESENT i FAULT nie wskazują tego samego czujnika."),
    _c("CMD-007", "Flaga CAN_OK jest ustawiona", Level.READONLY,
       ["common.yaml: status_sys_flags"],
       "Węzeł właśnie odpowiedział przez CAN. Zgłoszenie CAN_OK równego zeru "
       "w tej sytuacji oznacza, że flaga nie jest podtrzymywana.",
       "Bit 2 pola SYS jest ustawiony."),
    _c("CMD-008", "Nieprzydzielony opcode uniwersalny zwraca ERR_UNKNOWN_CMD",
       Level.READONLY,
       ["common.yaml: status_codes", "registry/opcode_ranges.yaml"],
       "Reakcja na komendę nieznaną musi być jawna. Milczenie jest nie do "
       "odróżnienia od utraty ramki, a OK — od wykonania czegoś.",
       "Opcode z wolnej części zakresu 0x00–0x1F daje status 0x01."),
    _c("CMD-009",
       "Nieprzydzielony opcode powszechnej praktyki zwraca ERR_UNKNOWN_CMD",
       Level.READONLY, ["registry/opcode_ranges.yaml"],
       "Jak wyżej, dla zakresu 0x20–0x5F.",
       "Opcode z wolnej części zakresu 0x20–0x5F daje status 0x01."),
    _c("CMD-010", "GET_STATUS_EXT zwraca układ o właściwej długości",
       Level.READONLY, ["common.yaml: status_ext_layout", "docs/status.md"],
       "Status rozszerzony niesie czas pracy i licznik uruchomień — bez nich "
       "nie da się odróżnić węzła stabilnego od takiego, który cyklicznie się "
       "restartuje.",
       "Transfer ma długość status_ext_layout (13 B w rewizji 2.1). Długość "
       "bazowa sprzed rewizji, w której dopisano pola (10 B), daje "
       "ostrzeżenie: to wcześniejsza rewizja, nie uszkodzenie."),
    _c("CMD-011", "GET_COUNTERS zwraca układ o właściwej długości",
       Level.READONLY,
       ["common.yaml: counters_layout", "docs/status.md#liczniki-diagnostyczne"],
       "Liczniki warstwy łącza pozwalają ocenić jakość magistrali bez "
       "analizatora. Brak ramek sam z siebie nie odróżnia ciszy od awarii.",
       "Transfer ma 16 bajtów zgodnie z counters_layout."),
    _c("CMD-012", "Licznik ramek odebranych rośnie", Level.READONLY,
       ["docs/status.md#liczniki-diagnostyczne"],
       "Tester właśnie wysłał do węzła kilkanaście ramek. Licznik, który stoi, "
       "nie jest prowadzony — a wtedy zero w nim nic nie znaczy.",
       "RX_FRAMES z drugiego odczytu jest większy niż z pierwszego."),
    _c("CMD-013", "Licznik ramek porzuconych przy nadawaniu wynosi zero",
       Level.READONLY,
       ["CONFORMANCE.md", "docs/walidacja.md#usterki-wykryte-podczas-migracji"],
       "Niezerowy TX_DROPPED oznacza, że węzeł porzuca ramki przy pełnej "
       "kolejce nadawczej zamiast czekać na miejsce. To właśnie ta usterka "
       "powodowała gubienie segmentów transferów.",
       "TX_DROPPED równa się zero."),
    _c("CMD-014", "GET_TIME zwraca 7 bajtów zegara", Level.READONLY,
       ["docs/komendy.md#set_time-0x0a-i-get_time-0x09"],
       "Wspólna oś czasu jest podstawą korelacji zapisów z wielu węzłów.",
       "Odpowiedź niesie 7 bajtów po bajcie statusu."),
    _c("CMD-015", "Flaga CAL_LOCKED zgadza się z parametrem CAL_LOCK",
       Level.READONLY,
       ["common.yaml: status_err2_flags", "common.yaml: universal_params/CAL_LOCK"],
       "Stan blokady kalibracji widać dwiema drogami. Rozbieżność oznacza, że "
       "operator może być przekonany o blokadzie, której nie ma.",
       "Bit CAL_LOCKED w ERR2 odpowiada wartości parametru 0x09."),
    _c("CMD-016", "Stan synchronizacji czasu spójny z flagą TIME_UNSYNCED",
       Level.READONLY,
       ["common.yaml: status_ext_layout", "common.yaml: time_sync",
        "docs/czas.md", "docs/adr/0007-wspolna-os-czasu.md"],
       "Od rewizji 2.1 status rozszerzony podaje źródło i wiek ostatniej "
       "synchronizacji. Węzeł, który po regeneracji protocol_gen nie wypełni "
       "nowych pól, nada tam zera — czyli „zsynchronizowany przed chwilą przez "
       "nieokreślonego nadawcę”, choć nie był zsynchronizowany wcale.",
       "TIME_SOURCE = 0xFF i TIME_AGE_S = 0xFFFF dokładnie wtedy, gdy ustawiona "
       "jest flaga ERR2.TIME_UNSYNCED. Węzeł wcześniejszej rewizji jest "
       "pomijany."),
]

# --------------------------------------------------------------------------- #
#  PAR — parametry
# --------------------------------------------------------------------------- #
_PAR = [
    _c("PAR-001", "LIST_PARAMS zwraca całkowitą liczbę rekordów",
       Level.READONLY,
       ["common.yaml: record_layouts/param_entry", "docs/komendy.md#list_params-0x13"],
       "Rozmiar rekordu pochodzi z record_layouts, nie ze stałej w narzędziu. "
       "Długość niepodzielna przez ten rozmiar oznacza ucięty albo nadmiarowy "
       "wpis, a wtedy cały dalszy rozbiór jest przesunięty.",
       "Długość transferu jest wielokrotnością rozmiaru rekordu param_entry."),
    _c("PAR-002", "Identyfikatory parametrów są unikalne i niezerowe",
       Level.READONLY, ["registry/opcode_ranges.yaml: param_ids"],
       "Identyfikator 0x00 jest niedozwolony, a duplikat czyni adresowanie "
       "parametru niejednoznacznym.",
       "Żaden identyfikator nie powtarza się i żaden nie równa się 0x00."),
    _c("PAR-003", "Parametry obowiązkowe są zadeklarowane", Level.READONLY,
       ["common.yaml: universal_params", "docs/komendy.md#parametry-uniwersalne"],
       "NODE_ID i TELEMETRY_PERIOD są obowiązkowe na każdym węźle — bez nich "
       "nie da się węzła przeadresować ani ustawić tempa telemetrii.",
       "Lista zawiera identyfikatory 0x01 i 0x02."),
    _c("PAR-004", "Typy parametrów uniwersalnych zgodne ze standardem",
       Level.READONLY, ["common.yaml: universal_params"],
       "Typ parametru jest zamrożony razem z jego numerem. Zapis u16 tam, gdzie "
       "host spodziewa się u8, przenosi śmieci do drugiego bajtu.",
       "Typ zgłoszony w LIST_PARAMS zgadza się z typem ze wspólnej bazy."),
    _c("PAR-005", "Identyfikatory leżą we właściwych zakresach warstw",
       Level.READONLY, ["registry/opcode_ranges.yaml: param_ids"],
       "Parametr specyficzny dla urządzenia w zakresie uniwersalnym przesłania "
       "parametr o narzuconym znaczeniu.",
       "Parametry o numerach 0x01–0x0F są parametrami uniwersalnymi ze "
       "wspólnej bazy, reszta ma numery od 0x10 wzwyż."),
    _c("PAR-006", "READ_PARAM odpowiada dla każdego zadeklarowanego parametru",
       Level.READONLY, ["docs/komendy.md"],
       "Parametr wymieniony w LIST_PARAMS, którego nie da się odczytać, jest "
       "deklaracją bez pokrycia.",
       "Każdy identyfikator z listy daje odpowiedź o statusie OK."),
    _c("PAR-007", "Długość odpowiedzi READ_PARAM zgodna z typem", Level.READONLY,
       ["common.yaml: universal_params"],
       "Host rozbiera wartość według typu z LIST_PARAMS. Krótsza odpowiedź daje "
       "wartość złożoną z przypadkowych bajtów.",
       "Liczba bajtów danych odpowiada rozmiarowi zgłoszonego typu."),
    _c("PAR-008", "Wartości parametrów uniwersalnych mieszczą się w zakresie",
       Level.READONLY, ["common.yaml: universal_params"],
       "Zakres jest częścią zamrożonego kontraktu. Wartość poza nim oznacza, że "
       "walidacja zapisu nie działa albo pamięć nieulotna jest uszkodzona.",
       "Każda odczytana wartość mieści się w przedziale min–max ze standardu."),
    _c("PAR-009", "READ_PARAM nieistniejącego parametru zwraca ERR_BAD_PARAM",
       Level.READONLY, ["common.yaml: status_codes"],
       "Odpowiedź OK na parametr, którego nie ma, podsuwa hostowi wartość "
       "wziętą znikąd.",
       "Identyfikator 0x00 oraz identyfikator spoza listy dają status 0x02."),
    _c("PAR-010", "NODE_ID zgadza się z adresem, pod którym węzeł odpowiada",
       Level.READONLY, ["common.yaml: universal_params/NODE_ID"],
       "Trzecie źródło tej samej informacji, obok pola NODE ramki "
       "identyfikacyjnej i adresu w identyfikatorze ramki.",
       "Odczytany parametr 0x01 równa się adresowi węzła."),
    _c("PAR-011", "Telemetria syntetyczna jest wyłączona", Level.READONLY,
       ["common.yaml: universal_params/TELEMETRY_SYNTH"],
       "Wartość 1 sprawia, że kanał bez źródła nadaje dane wymyślone zamiast "
       "zgłaszać brak danych. Ustawienie nie należy do instalacji pomiarowej, "
       "a odczyty z takiego przebiegu nie są świadectwem o czujnikach.",
       "Parametr 0x06 ma wartość 0 albo nie jest zaimplementowany."),
]

# --------------------------------------------------------------------------- #
#  SEN — czujniki
# --------------------------------------------------------------------------- #
_SEN = [
    _c("SEN-001", "LIST_SENSORS zwraca całkowitą liczbę rekordów",
       Level.READONLY,
       ["common.yaml: record_layouts/sensor_entry", "docs/komendy.md"],
       "Rekord to identyfikator i status. Rozmiar pochodzi z record_layouts; "
       "długość niepodzielna przez niego przesuwa rozbiór całej listy.",
       "Długość transferu jest wielokrotnością rozmiaru rekordu sensor_entry."),
    _c("SEN-002", "Identyfikatory czujników pochodzą z rejestru globalnego",
       Level.READONLY, ["registry/sensor_types.yaml", "CONFORMANCE.md"],
       "Identyfikator czujnika jedzie w polu OBJ zdarzeń. Zdarzenia są "
       "asynchroniczne, więc host może odebrać SENSOR_FAULT zanim pozna typ "
       "węzła — numer musi znaczyć to samo u każdego nadawcy.",
       "Każdy identyfikator jest zarejestrowany, żaden nie równa się 0x00 "
       "i żaden się nie powtarza."),
    _c("SEN-003", "Status czujnika należy do zbioru zdefiniowanego",
       Level.READONLY, ["common.yaml: sensor_status_codes"],
       "Rozróżnienie ABSENT i DISABLED jest operacyjne: pierwszy stan wskazuje "
       "usterkę instalacji, drugi decyzję konfiguracyjną.",
       "Status każdego czujnika mieści się w zakresie 0x00–0x03."),
    _c("SEN-004", "Bitmapy PRESENT i FAULT zgodne z listą czujników",
       Level.READONLY,
       ["docs/status.md", "host/python/mpcan/universal.py: sensor_order_from_list"],
       "Bitmapy są indeksowane pozycją na własnej liście czujników węzła. "
       "Rozjazd między listą a bitmapą pokazuje hostowi awarię niewłaściwego "
       "czujnika.",
       "Bit na pozycji i w bitmapie PRESENT odpowiada statusowi i-tego czujnika "
       "z listy; analogicznie FAULT."),
    _c("SEN-005",
       "READ_SENSOR zwraca rekordy odczytów albo zgłasza brak danych",
       Level.READONLY,
       ["common.yaml: record_layouts/sensor_reading",
        "docs/adr/0003-uklady-ladunkow.md"],
       "Rekord odczytu opisuje wielkość, wartość i status względem limitów. "
       "Czujnik OBECNY, który nie ma w tej chwili żadnego odczytu, odpowiada "
       "ERR_NOT_READY zamiast strumienia — dotyczy to detektora czekającego na "
       "zdarzenie oraz czujnika, który z założenia nie raportuje wielkości "
       "(puste „provides” w rejestrze, jak ekspander wejść). Standard tej "
       "ścieżki nie przewidywał do 2026-09-20, więc zachowanie zasadne było "
       "zgłaszane jako naruszenie.",
       "Odpowiedzią jest transfer o długości będącej wielokrotnością rozmiaru "
       "rekordu sensor_reading albo ERR_NOT_READY."),
    _c("SEN-006", "Wielkości zwracane przez czujnik zgodne z rejestrem",
       Level.READONLY, ["registry/sensor_types.yaml", "registry/quantities.yaml"],
       "Rejestr podaje, co dany typ czujnika mierzy. Wielkość spoza tej listy "
       "oznacza albo błędny identyfikator czujnika, albo błędny identyfikator "
       "wielkości — jedno i drugie psuje generycznego rejestratora.",
       "Każda zwrócona wielkość jest zarejestrowana i występuje w polu "
       "„provides” tego czujnika."),
    _c("SEN-007", "Status odczytu należy do zbioru zdefiniowanego", Level.READONLY,
       ["common.yaml: reading_status_codes", "docs/status.md"],
       "Status odnosi odczyt do limitów zakresu. Wartość spoza zbioru nie daje "
       "się przypisać do żadnej klasy wiarygodności.",
       "Każdy status odczytu mieści się w zakresie 0x00–0x04."),
    _c("SEN-008", "READ_SENSOR czujnika nieobecnego zwraca ERR_SENSOR_ABSENT",
       Level.READONLY, ["common.yaml: status_codes"],
       "Czujnik zgłoszony na liście jako nieobecny nie może jednocześnie "
       "zwracać odczytów.",
       "Dla czujnika o statusie ABSENT odpowiedzią jest status 0x04."),
    _c("SEN-009", "READ_SENSOR nieznanego czujnika jest odrzucany",
       Level.READONLY, ["common.yaml: status_codes"],
       "Identyfikator spoza listy węzła musi zostać odrzucony jawnym kodem.",
       "Odpowiedzią jest ERR_SENSOR_ABSENT albo ERR_BAD_PARAM."),
    _c("SEN-010", "Status odczytu inny niż OK wymaga capability RANGE_LIMITS",
       Level.READONLY, ["common.yaml: capabilities/RANGE_LIMITS"],
       "Limity zakresu to funkcja opcjonalna. Węzeł, który jej nie zgłasza, "
       "a mimo to rozróżnia stany zakresu, wprowadza hosta w błąd co do tego, "
       "czego może się po nim spodziewać.",
       "Status różny od OK występuje tylko przy zgłoszonym RANGE_LIMITS."),
]

# --------------------------------------------------------------------------- #
#  CHN — kanaly telemetrii
# --------------------------------------------------------------------------- #
_CHN = [
    _c("CHN-001", "LIST_CHANNELS zwraca całkowitą liczbę rekordów",
       Level.READONLY,
       ["common.yaml: record_layouts/channel_entry",
        "docs/komendy.md#list_channels-0x14"],
       "Rekord to identyfikator wielkości i flagi. Rozmiar pochodzi "
       "z record_layouts.",
       "Długość transferu jest wielokrotnością rozmiaru rekordu channel_entry."),
    _c("CHN-002", "Identyfikatory kanałów pochodzą z rejestru wielkości",
       Level.READONLY, ["registry/quantities.yaml", "CONFORMANCE.md"],
       "Identyfikator kanału JEST identyfikatorem wielkości fizycznej. To "
       "jedyna własność, dzięki której generyczny rejestrator dekoduje "
       "telemetrię nie wiedząc, z czym rozmawia.",
       "Każdy kanał jest zarejestrowaną wielkością, żaden nie równa się 0x00 "
       "i żaden się nie powtarza."),
    _c("CHN-003",
       "READ_AVG odpowiada układem read_avg_layout dla kanału aktywnego",
       Level.READONLY,
       ["common.yaml: read_avg_layout", "docs/adr/0003-uklady-ladunkow.md"],
       "Kanał zgłoszony jako aktywny ma źródło danych, więc odczyt bieżącej "
       "wartości musi być możliwy. Do 2026-09-20 standard nie określał układu "
       "tej odpowiedzi wcale: węzły odsyłały cały ładunek telemetrii, obcinany "
       "po drodze do siedmiu bajtów, a host czytający wartość od offsetu 0 "
       "dostawał ją przesuniętą o dwa bajty. Obie strony były „zgodne ze "
       "standardem”, bo standard milczał.",
       "Odpowiedź ma status OK i długość zgodną z read_avg_layout."),
    _c("CHN-004", "READ_AVG nieznanego kanału jest odrzucany", Level.READONLY,
       ["common.yaml: status_codes"],
       "Kanał spoza listy węzła musi zostać odrzucony jawnym kodem, nie "
       "wartością domyślną.",
       "Odpowiedzią jest ERR_BAD_PARAM albo ERR_SENSOR_ABSENT."),
    _c("CHN-005", "READ_AVG zgadza się z telemetrią nadaną wokół odczytu",
       Level.READONLY, ["docs/telemetria.md"],
       "Dwie drogi do tej samej wielkości. Wartość READ_AVG porównuje się "
       "z ramkami telemetrii kanału nadanymi tuż przed odczytem i tuż po nim, "
       "a nie z ostatnią ramką sesji — wielkość zmienna w czasie po kilku "
       "minutach ma już inną wartość. Brak równości z obiema ramkami oznacza, "
       "że telemetria i odczyt na żądanie sięgają do różnych źródeł.",
       "READ_AVG jest równy ramce telemetrii nadanej tuż przed odczytem albo "
       "tuż po nim (kontrola ostrzegawcza)."),
]

# --------------------------------------------------------------------------- #
#  ERR — bledy i bajty zabezpieczajace
# --------------------------------------------------------------------------- #
_ERR = [
    _c("ERR-001", "RESET bez bajtu zabezpieczającego jest odrzucany",
       Level.READONLY,
       ["CONFORMANCE.md", "common.yaml: universal_opcodes/RESET"],
       "Bajt zabezpieczający jest jedyną rzeczą, która dzieli przypadkową ramkę "
       "od resetu węzła w instalacji pomiarowej.",
       "Żądanie z pustym ładunkiem daje ERR_BAD_PARAM, a węzeł nie restartuje "
       "się."),
    _c("ERR-002", "RESET z błędnym bajtem zabezpieczającym jest odrzucany",
       Level.READONLY, ["CONFORMANCE.md"],
       "Sprawdzenie samej obecności danych nie wystarczy — liczy się wartość.",
       "Żądanie z bajtem innym niż 0xA5 daje ERR_BAD_PARAM."),
    _c("ERR-003", "ENTER_BOOTLOADER bez bajtu zabezpieczającego jest odrzucany",
       Level.READONLY, ["CONFORMANCE.md", "docs/warstwy.md#numer-przyjety"],
       "Numer 0x0D znaczy GET_OUTPUT w profilu 0. Bajt zabezpieczający "
       "rozstrzyga niezgodność w obu kierunkach i nie może być pominięty.",
       "Żądanie z pustym ładunkiem daje ERR_BAD_PARAM, a węzeł nadal odpowiada."),
    _c("ERR-004", "ENTER_BOOTLOADER z błędnym bajtem jest odrzucany",
       Level.READONLY, ["CONFORMANCE.md"],
       "Jak wyżej, dla wartości innej niż 0xB0.",
       "Żądanie z bajtem innym niż 0xB0 daje ERR_BAD_PARAM."),
    _c("ERR-005", "Węzeł odpowiada po sondach bajtów zabezpieczających",
       Level.READONLY, ["CONFORMANCE.md"],
       "Kontrola domykająca: gdyby któraś sonda przeszła mimo braku bajtu "
       "zabezpieczającego, węzeł właśnie by się zresetował albo wszedł "
       "w bootloader. Milczenie po sondach jest wynikiem badania, nie awarią "
       "testu.",
       "PING po zakończeniu sond daje OK, a w międzyczasie nie przyszło "
       "zdarzenie BOOT."),
    _c("ERR-006", "Kody statusu należą do zbioru zdefiniowanego", Level.READONLY,
       ["common.yaml: status_codes"],
       "Kod spoza zbioru host pokazuje jako liczbę, bo nie ma jak go "
       "zinterpretować.",
       "Każdy zaobserwowany bajt statusu mieści się w zakresie 0x00–0x08."),
    _c("ERR-007", "Kod ERR_CRC nie jest używany", Level.READONLY,
       ["common.yaml: status_codes/ERR_CRC"],
       "Numer 0x09 jest zarezerwowany i nieużywany: klasyczny CAN ma własne "
       "CRC-15 ze sprzętową retransmisją, więc CRC aplikacyjne byłoby "
       "redundantne. Użycie tego numeru do czego innego zamknie drogę jego "
       "ewentualnemu przyszłemu znaczeniu.",
       "Żaden zaobserwowany bajt statusu nie równa się 0x09."),
    _c("ERR-008", "LOAD_DEFAULTS bez bajtu zabezpieczającego jest odrzucany",
       Level.WRITE,
       ["CONFORMANCE.md", "common.yaml: universal_opcodes/LOAD_DEFAULTS"],
       "Komenda kasuje całą konfigurację wraz z kalibracją, więc ma tę samą "
       "klasę ochrony co RESET. Sonda należy do poziomu zapisu, a nie odczytu, "
       "bo skutek jej przejścia na węźle niezgodnym jest nieodwracalny: "
       "zasilanie nie przywróci skasowanej kalibracji.",
       "Żądanie z pustym ładunkiem daje ERR_BAD_PARAM."),
]

# --------------------------------------------------------------------------- #
#  STR — transport segmentowany
# --------------------------------------------------------------------------- #
_STR = [
    _c("STR-001", "Indeksy segmentów tworzą ciąg od zera bez luk i powtórzeń",
       Level.READONLY, ["docs/telemetria.md#stream-transfery-segmentowane"],
       "Transfer jest kompletny dopiero wtedy, gdy zebrane zostały wszystkie "
       "indeksy od zera. Luka oznacza zgubiony segment.",
       "Zebrane indeksy to dokładnie 0..N-1, każdy raz."),
    _c("STR-002", "Dokładnie jeden segment ma ustawiony znacznik końca",
       Level.READONLY, ["common.yaml: stream_header"],
       "Znacznik końca wyznacza liczbę segmentów. Dwa znaczniki albo żaden "
       "czynią liczbę segmentów nieokreśloną.",
       "Bit 7 nagłówka występuje w jednym segmencie transferu."),
    _c("STR-003", "Segment końcowy ma najwyższy indeks", Level.READONLY,
       ["common.yaml: stream_header"],
       "Znacznik końca na segmencie o niższym indeksie uciąłby transfer.",
       "Indeks segmentu ze znacznikiem końca równa się N-1."),
    _c("STR-004", "Ładunek segmentu nie przekracza siedmiu bajtów",
       Level.READONLY, ["docs/telemetria.md"],
       "Bajt zerowy ramki zajmuje nagłówek segmentu, zostaje siedem.",
       "Każdy segment ma najwyżej 8 bajtów danych."),
    _c("STR-005", "Segmenty docierają w kolejności nadania", Level.READONLY,
       ["CONFORMANCE.md", "docs/telemetria.md#wymagania-wobec-nadawcy"],
       "Przy jednakowych identyfikatorach — a takie mają wszystkie segmenty "
       "jednego transferu — kontroler z kilkoma skrzynkami nadawczymi nadaje "
       "według numeru skrzynki, nie momentu zgłoszenia, dopóki nie włączy się "
       "trybu FIFO (STM32 bxCAN: TransmitFifoPriority). Odbiór "
       "w kolejności 0, 1, 3, 2 jest objawem tego ustawienia. Host musi to "
       "znieść, ale nadawca ma nadawać po kolei.",
       "Kolejność odbioru odpowiada kolejności indeksów (kontrola "
       "ostrzegawcza)."),
    _c("STR-006", "Powtarzane transfery nie gubią segmentów", Level.READONLY,
       ["CONFORMANCE.md", "docs/walidacja.md#usterki-wykryte-podczas-migracji"],
       "Segmenty są kolejkowane szybciej, niż magistrala zdąży je wysłać. "
       "Nadawca, który porzuca nadmiar zamiast czekać na miejsce w kolejce, "
       "gubi segmenty dopiero pod obciążeniem — pojedynczy transfer tego nie "
       "pokaże. Przypadek historyczny: LIST_PARAMS nadawał 39 segmentów, "
       "docierało 35.",
       "Seria powtórzonych transferów kończy się bez ani jednego transferu "
       "niekompletnego."),
    _c("STR-007", "Po zakończeniu transferu nie przychodzą dodatkowe segmenty",
       Level.READONLY, ["docs/telemetria.md"],
       "Segment po znaczniku końca trafia do następnego transferu tej samej "
       "komendy i psuje go.",
       "W oknie po domknięciu transferu nie ma segmentów o tym samym "
       "identyfikatorze."),
    _c("STR-008", "Segmenty pośrednie są wypełnione zgodnie z rodzajem transferu",
       Level.READONLY,
       ["common.yaml: stream_header", "docs/telemetria.md",
        "docs/adr/0003-uklady-ladunkow.md"],
       "Transfer bez struktury rekordowej wypełnia segment do końca. Transfer "
       "złożony z rekordów o stałym rozmiarze wolno — i zaleca się — kończyć na "
       "granicy rekordu, żeby żaden rekord nie był dzielony między ramki: "
       "przy rekordzie 3 B segment niesie dwa komplety, czyli 6 z 7 bajtów. "
       "Kosztem jest jeden segment więcej na każde sześć bajtów, zyskiem — "
       "odbiorca składający transfer bez pamiętania ogona z poprzedniej ramki. "
       "Kontrola raportuje to jako informację, nie zastrzeżenie.",
       "Segment pośredni niesie tyle bajtów, ile wynika z rozmiaru rekordu, "
       "a przy transferze bez rekordów — pełne 7 bajtów."),
]

# --------------------------------------------------------------------------- #
#  ADR — adresacja
# --------------------------------------------------------------------------- #
_ADR = [
    _c("ADR-001", "Węzeł nie odpowiada na żądanie adresowane do innego węzła",
       Level.READONLY, ["common.yaml: id_layout/NODE", "docs/model.md"],
       "Węzeł odpowiadający na cudzy adres zalewa magistralę i uniemożliwia "
       "jednoznaczne przypisanie odpowiedzi do nadawcy.",
       "Żądanie pod adres nieużywany nie wywołuje odpowiedzi od badanego węzła."),
    _c("ADR-002", "Na jedno żądanie przychodzi dokładnie jedna odpowiedź",
       Level.READONLY,
       ["registry/node_addresses.yaml#wykrywanie-konfliktu-adresow"],
       "Dwa węzły o tym samym adresie to cicha korupcja danych: odpowiedzi "
       "mieszają się nierozróżnialnie. Podwójna odpowiedź na PING jest "
       "pierwszym objawem.",
       "Liczba odpowiedzi RESPONSE na pojedyncze PING wynosi jeden."),
    _c("ADR-003", "Ramka identyfikacyjna nie zmienia UID między odczytami",
       Level.READONLY, ["registry/node_addresses.yaml"],
       "Różne UID w kolejnych odpowiedziach spod jednego adresu oznaczają dwa "
       "fizyczne egzemplarze o tym samym NODE_ID.",
       "Kolejne odczyty GET_INFO zwracają ten sam UID."),
    _c("ADR-004", "Węzeł nie zgłasza konfliktu adresów", Level.PASSIVE,
       ["common.yaml: universal_events/ADDR_CONFLICT"],
       "Węzeł, który wykrył konflikt, wstrzymuje telemetrię. Stan ten musi być "
       "widoczny w raporcie, bo tłumaczy brak danych.",
       "W oknie obserwacji nie ma zdarzenia ADDR_CONFLICT ani flagi "
       "ADDR_CONFLICT w statusie rozszerzonym."),
]

# --------------------------------------------------------------------------- #
#  TLM — telemetria
# --------------------------------------------------------------------------- #
_TLM = [
    _c("TLM-001", "Węzeł zgłaszający capability TELEMETRY nadaje telemetrię",
       Level.PASSIVE, ["common.yaml: capabilities/TELEMETRY"],
       "Deklaracja bez pokrycia. Rejestrator zbudowany na tej bitmapie czekałby "
       "na dane, które nie przyjdą.",
       "W oknie obserwacji odebrano co najmniej jedną ramkę TELEMETRY z adresu "
       "badanego węzła."),
    _c("TLM-002", "Identyfikator kanału pochodzi z rejestru wielkości",
       Level.PASSIVE, ["registry/quantities.yaml", "CONFORMANCE.md"],
       "Kanał o numerze nadanym lokalnie jest dla generycznego rejestratora "
       "nierozszyfrowywalny — a telemetria jest rozgłaszana, więc odbiorca nie "
       "musi znać nadawcy.",
       "Każdy zaobserwowany kanał jest zarejestrowaną wielkością fizyczną."),
    _c("TLM-003", "Zbiór nadawanych kanałów zgodny z LIST_CHANNELS",
       Level.PASSIVE, ["docs/komendy.md#list_channels-0x14"],
       "Enumeracja kanałów ma pozwolić hostowi przygotować się na to, co "
       "przyjdzie. Kanał nadawany, a niezgłoszony, omija te przygotowania.",
       "Każdy nadawany kanał występuje w LIST_CHANNELS."),
    _c("TLM-004", "Ładunek telemetrii ma osiem bajtów", Level.PASSIVE,
       ["common.yaml: telemetry_payload"],
       "Układ ładunku jest stały: licznik, flagi, wartość i miara jakości. "
       "Krótsza ramka zmusza odbiorcę do domyślania się brakujących pól.",
       "Każda ramka TELEMETRY niesie dokładnie 8 bajtów."),
    _c("TLM-005", "Licznik sekwencji rośnie o jeden w obrębie kanału",
       Level.PASSIVE, ["docs/telemetria.md", "CONFORMANCE.md"],
       "Licznik prowadzony osobno dla każdego kanału pozwala wykryć zgubione "
       "ramki. Przeskok albo cofnięcie w trakcie sesji oznacza ramki gubione "
       "przez węzeł albo licznik indeksowany identyfikatorem wielkości zamiast "
       "pozycją kanału. Dwa wyjątki są zachowaniem poprawnym i kontrola je "
       "pomija z opisem: **restart węzła** (nieciągłość po zdarzeniu `BOOT` — "
       "restart zeruje licznik na każdym kanale; bez tego badanie na poziomie "
       "„pełny”, gdzie tester sam wysyła `RESET`, kończyło się fałszywym "
       "zgłoszeniem) oraz **zaległości sprzed sesji** (paczka ramek na "
       "początku obserwacji, o odstępach dużo krótszych od okresu, a po niej "
       "luka — ramki porzucone, gdy węzeł był sam na magistrali, ADR 0013).",
       "Kolejne ramki kanału mają licznik rosnący o 1 modulo 256, poza "
       "zerowaniem następującym po restarcie węzła."),
    _c("TLM-006", "Flagi zakresu wymagają capability RANGE_LIMITS", Level.PASSIVE,
       ["common.yaml: telemetry_flags", "common.yaml: capabilities/RANGE_LIMITS"],
       "Jak SEN-010, po stronie telemetrii.",
       "Flagi RANGE_WARN i RANGE_ERR_DROPPED występują tylko przy zgłoszonym "
       "RANGE_LIMITS."),
    _c("TLM-007", "Liczba źródeł jest niezerowa przy ważnej wartości",
       Level.PASSIVE, ["common.yaml: telemetry_source_count"],
       "Pole czyni fuzję czujników przezroczystą: wartość z siedmiu źródeł jest "
       "odróżnialna od wartości z jednego. Zero źródeł przy ustawionej fladze "
       "VALID jest sprzecznością.",
       "Przy VALID równym 1 liczba źródeł jest większa od zera (kontrola "
       "ostrzegawcza)."),
    _c("TLM-008", "Węzeł bez capability TELEMETRY nie nadaje telemetrii",
       Level.PASSIVE, ["common.yaml: capabilities/TELEMETRY"],
       "Odwrotność TLM-001. Ruch niezgłoszony w bitmapie jest dla hosta "
       "generycznego zaskoczeniem.",
       "Brak ramek TELEMETRY z adresu węzła, który nie zgłosił capability."),
]

# --------------------------------------------------------------------------- #
#  EVT — zdarzenia
# --------------------------------------------------------------------------- #
_EVT = [
    _c("EVT-001", "Żaden kod zdarzenia nie należy do wycofanych", Level.PASSIVE,
       ["common.yaml: retired_events", "docs/warstwy.md#kody-zdarzen-wycofane"],
       "Zdarzenia są groźniejsze od opcode'ów: nie mają bajtu "
       "zabezpieczającego, który mógłby rozstrzygnąć niezgodność, a host może "
       "je odebrać zanim zdąży zidentyfikować nadawcę.",
       "Żaden zaobserwowany kod nie równa się 0x02, 0x0A ani 0x0B."),
    _c("EVT-002",
       "Kody zdarzeń należą do warstwy uniwersalnej albo specyficznej",
       Level.PASSIVE, ["registry/opcode_ranges.yaml: event_codes"],
       "Kod 0x00 jest niedozwolony, a kod z nieprzydzielonej części zakresu "
       "uniwersalnego jest dla hosta nieinterpretowalny.",
       "Każdy kod jest zdefiniowanym zdarzeniem uniwersalnym albo leży "
       "w zakresie 0x20–0xFF."),
    _c("EVT-003", "Źródło zdarzenia to SYSTEM albo czujnik z rejestru",
       Level.PASSIVE, ["common.yaml: event_sources", "registry/sensor_types.yaml"],
       "Pole OBJ zdarzenia niesie identyfikator czujnika. Numer spoza rejestru "
       "wskazuje na czujnik, którego host nie umie nazwać.",
       "Źródło równa się 0x00 albo jest zarejestrowanym identyfikatorem "
       "czujnika."),
    _c("EVT-004", "Długość ładunku zdarzenia zgodna z układem ze standardu",
       Level.PASSIVE,
       ["common.yaml: event_payloads", "docs/telemetria.md#zdarzenia",
        "docs/adr/0003-uklady-ladunkow.md"],
       "Układy ładunków są częścią kontraktu, a krótszy ładunek zmusza hosta do "
       "interpretacji brakujących pól jako zer. Do 2026-09-20 układy istniały "
       "wyłącznie jako proza w polu „desc”: każdy odbiorca parsował je z tekstu "
       "i każdy mógł policzyć inaczej. Tester policzył sześć pól HEARTBEAT jako "
       "sześć bajtów, pomijając szerokość uptime_s, i zgłosił naruszenie na "
       "węźle, który miał rację. Długość bierze się teraz z event_payloads.",
       "Ładunek ma długość wynikającą z układu w common.yaml. Zdarzenie, "
       "którego standard nie rozstrzyga, nie jest sprawdzane. Rozbieżność "
       "zdarzenia o statusie provisional (synchronizacja precyzyjna) daje "
       "ostrzeżenie, nie niezgodność."),
    _c("EVT-005", "Zdarzenie HEARTBEAT jest nadawane", Level.PASSIVE,
       ["common.yaml: universal_events/HEARTBEAT",
        "common.yaml: universal_params/HEARTBEAT_PERIOD"],
       "Host uznaje węzeł za utracony po braku zdarzenia przez trzy okresy. "
       "Węzeł, który zadeklarował parametr okresu, a nie nadaje, będzie "
       "cyklicznie znikał z widoku hosta.",
       "W oknie obserwacji odebrano HEARTBEAT, gdy węzeł deklaruje parametr "
       "HEARTBEAT_PERIOD."),
    _c("EVT-006", "Zdarzenie CRITICAL_ALARM zgodne z flagą CRITICAL statusu",
       Level.PASSIVE,
       ["common.yaml: universal_events/CRITICAL_ALARM", "docs/status.md"],
       "Zdarzenie jest wyzwalane narastającym zboczem tej samej flagi, którą "
       "widać w GET_STATUS. Rozbieżność oznacza dwa niezależne źródła prawdy "
       "o stanie krytycznym.",
       "Ładunek zdarzenia zgadza się z bajtami SYS i ERR odczytanymi "
       "z GET_STATUS."),
]

# --------------------------------------------------------------------------- #
#  SYN — wspolna os czasu (rewizja 2.1, ADR 0007)
# --------------------------------------------------------------------------- #
_SYN = [
    _c("SYN-001", "Wzorzec czasu nadaje SET_TIME_SYNC ze swoim adresem w ARG",
       Level.PASSIVE,
       ["common.yaml: universal_opcodes/SET_TIME_SYNC", "common.yaml: time_sync",
        "common.yaml: universal_params/TIME_SYNC_PERIOD", "docs/czas.md"],
       "Wzorzec czasu (TIME_SOURCE) rozgłasza czas bez pośrednictwa hosta. "
       "Adres w ARG daje każdemu źródłu osobny identyfikator — dwa źródła "
       "nadające jednocześnie rozstrzyga zwykły arbitraż, zamiast kolizji ramek "
       "o tym samym ID — i mówi odbiorcom, od kogo mają czas.",
       "W oknie obserwacji co najmniej półtora razy dłuższym od "
       "TIME_SYNC_PERIOD odebrano SET_TIME_SYNC z ARG równym adresowi węzła. "
       "Okres 0 (wzorzec wyłączony) pomija kontrolę."),
    _c("SYN-002", "Rozgłoszenie wzorca czasu ma układ time_sync_layout",
       Level.PASSIVE, ["common.yaml: time_sync_layout", "docs/czas.md"],
       "Wzorzec rewizji 2.1 nadaje pełny układ: bez bajtu QUALITY odbiorcy nie "
       "mają według czego wybrać lepszego z dwóch źródeł.",
       "Każda ramka wzorca ma 7 B, pole MS mieści się w 0–999, a QUALITY nie "
       "ustawia bitów zarezerwowanych."),
    _c("SYN-003", "Węzeł bez TIME_SOURCE nie podaje się za źródło czasu",
       Level.PASSIVE, ["common.yaml: capabilities/TIME_SOURCE"],
       "Host generyczny rozpoznaje wzorzec czasu po bicie CAPABILITIES. Węzeł, "
       "który nadaje czas bez deklaracji, wymyka się regule wyboru źródła i "
       "konfiguracji przez TIME_SYNC_PERIOD.",
       "Żadne rozgłoszenie SET_TIME_SYNC nie niesie w ARG adresu węzła, który "
       "nie deklaruje TIME_SOURCE."),
    _c("SYN-004", "Pary TIME_SYNC i TIME_FOLLOW_UP są kompletne",
       Level.PASSIVE,
       ["common.yaml: common_practice_events", "common.yaml: event_payloads",
        "docs/czas.md#poziom-2-synchronizacja-precyzyjna"],
       "Synchronizacja precyzyjna jest dwufazowa: odbiorca zapisuje chwilę "
       "początku ramki TIME_SYNC, a czas wzorcowy tej chwili dostaje w "
       "TIME_FOLLOW_UP o tym samym SEQ. Zdarzenia mają status provisional, "
       "więc rozbieżność jest ostrzeżeniem.",
       "Każde TIME_FOLLOW_UP ma poprzedzające TIME_SYNC o tym samym SEQ, nie "
       "później niż follow_up_window_ms, a USEC < 1 000 000."),
    _c("SYN-005", "Zdarzenia synchronizacji nadaje wyłącznie wzorzec czasu",
       Level.PASSIVE, ["common.yaml: common_practice_events"],
       "Odbiorcy synchronizacji precyzyjnej przyjmują czas od nadawcy zdarzeń "
       "TIME_SYNC. Nadawca bez deklaracji TIME_SOURCE jest dla hosta "
       "niewidoczny jako wzorzec.",
       "Węzeł nadający TIME_SYNC albo TIME_FOLLOW_UP deklaruje TIME_SOURCE."),
]

# --------------------------------------------------------------------------- #
#  TIM — czasy (bez kryterium)
# --------------------------------------------------------------------------- #
_TIM = [
    _c("TIM-001", "Czas odpowiedzi jednoramkowej", Level.READONLY, ["--"],
       "Standard nie określa dopuszczalnego czasu odpowiedzi, więc tester go "
       "nie ocenia. Rozkład jest raportowany jako dana porównawcza: między "
       "węzłami i między wersjami firmware tego samego węzła.",
       "Pomiar bez kryterium zgodności."),
    _c("TIM-002", "Czas domknięcia transferu segmentowanego", Level.READONLY,
       ["--"],
       "Jak wyżej, dla odpowiedzi wieloramkowych — tu dokłada się czas "
       "kolejkowania segmentów.",
       "Pomiar bez kryterium zgodności."),
    _c("TIM-003", "Odstęp między segmentami transferu", Level.READONLY, ["--"],
       "Odstęp dużo większy od czasu ramki na magistrali wskazuje na "
       "kolejkowanie w pętli głównej zamiast w przerwaniu.",
       "Pomiar bez kryterium zgodności."),
    _c("TIM-004", "Okres nadawania telemetrii", Level.PASSIVE,
       ["common.yaml: universal_params/TELEMETRY_PERIOD"],
       "Zmierzony okres zestawiony z wartością parametru TELEMETRY_PERIOD. "
       "Standard nie podaje tolerancji, więc wynik jest raportowany, a nie "
       "oceniany. Odstępy obejmujące zdarzenie `BOOT` są pomijane: po restarcie "
       "odmierzanie zaczyna się od zera, więc taki odstęp jest sumą resztki "
       "sprzed restartu i czasu rozruchu, a nie okresem nadawania.",
       "Pomiar bez kryterium zgodności."),
    _c("TIM-005", "Okres zdarzenia HEARTBEAT", Level.PASSIVE,
       ["common.yaml: universal_params/HEARTBEAT_PERIOD"],
       "Jak wyżej, dla zdarzenia diagnostycznego. Pominięcie odstępów "
       "obejmujących restart ma tu największe znaczenie: przy okresie 10 s "
       "w oknie 30 s mieszczą się dwa, może trzy zdarzenia, a przebieg na "
       "poziomie „pełny” sam zadaje `RESET` — jeden skażony odstęp byłby całą "
       "medianą. Gdy po odrzuceniu nie zostaje żaden odstęp, kontrola mówi to "
       "wprost, zamiast podawać liczbę bez pokrycia.",
       "Pomiar bez kryterium zgodności."),
    _c("TIM-006", "Liczba przekroczeń limitu oczekiwania", Level.READONLY, ["--"],
       "Limit oczekiwania jest ustawieniem testera, nie wymaganiem standardu. "
       "Jego przekroczenia są jednak istotne: pokazują, ile razy węzeł nie "
       "odpowiedział w czasie, który tester uznał za rozsądny.",
       "Pomiar bez kryterium zgodności."),
]

# --------------------------------------------------------------------------- #
#  WR — zapisy z przywroceniem
# --------------------------------------------------------------------------- #
_WR = [
    _c("WR-001", "Zapis wartości poza zakresem jest odrzucany", Level.WRITE,
       ["common.yaml: universal_params", "common.yaml: status_codes/ERR_OUT_OF_RANGE"],
       "Zakres parametru uniwersalnego jest częścią zamrożonego kontraktu. "
       "Firmware, które go nie egzekwuje, da się wprowadzić w stan nieopisany "
       "przez standard jedną ramką.",
       "WRITE_PARAM wartością spoza min–max daje ERR_OUT_OF_RANGE."),
    _c("WR-002", "Wartość parametru nie zmieniła się po odrzuconym zapisie",
       Level.WRITE, ["--"],
       "Odrzucenie ma być całkowite. Zapis częściowo wykonany, a potem "
       "zgłaszany jako błąd, jest gorszy od obu czystych wyników.",
       "Odczyt po odrzuconym zapisie zwraca wartość sprzed próby."),
    _c("WR-003",
       "Zapis parametru kalibracyjnego przy założonej blokadzie jest odrzucany",
       Level.WRITE, ["CONFORMANCE.md", "common.yaml: universal_params/CAL_LOCK"],
       "Metrologia węzła nie może zostać zmieniona jedną przypadkową ramką. "
       "Zdjęcie blokady jest świadomą, osobną czynnością operatora. Tester "
       "zapisuje wartość właśnie odczytaną, więc nawet przejście zapisu nie "
       "zmienia nastawy.",
       "Przy CAL_LOCK równym 1 zapis parametru z flagą kalibracyjną daje "
       "ERR_READONLY."),
    _c("WR-004", "Zapis parametru tylko do odczytu jest odrzucany", Level.WRITE,
       ["docs/komendy.md#list_params-0x13"],
       "Flaga dostępu z LIST_PARAMS ma być egzekwowana, a nie tylko zgłaszana.",
       "Zapis parametru bez flagi zapisu daje ERR_READONLY."),
    _c("WR-005",
       "Zapis wartości dopuszczalnej jest przyjmowany i widoczny w odczycie",
       Level.WRITE, ["common.yaml: universal_opcodes/WRITE_PARAM"],
       "Sprawdzenie drogi pozytywnej: bez niego kontrole odrzuceń można by "
       "zaliczyć, odrzucając wszystko.",
       "WRITE_PARAM wartością z zakresu daje OK, a READ_PARAM ją potwierdza."),
    _c("WR-006", "Wartość pierwotna została przywrócona", Level.WRITE, ["--"],
       "Tester ma zostawić węzeł w stanie, w jakim go zastał. Kontrola jest "
       "częścią raportu, żeby było widać, że przywrócenie się powiodło — a nie "
       "tylko że zostało podjęte.",
       "Po zakończeniu zapisów każdy zmieniony parametr ma wartość sprzed "
       "testu."),
    _c("WR-007", "Zapis parametru zgłasza zdarzenie CONFIG_CHANGED", Level.WRITE,
       ["common.yaml: universal_events/CONFIG_CHANGED"],
       "Zdarzenie pozwala drugiemu hostowi zauważyć zmianę dokonaną nie przez "
       "niego. Bez niego dwa stanowiska rozjeżdżają się po cichu.",
       "Po udanym zapisie przychodzi zdarzenie z identyfikatorem parametru "
       "(kontrola ostrzegawcza)."),
    _c("WR-008", "CLEAR_COUNTERS zeruje liczniki diagnostyczne", Level.WRITE,
       ["common.yaml: common_practice_opcodes/CLEAR_COUNTERS"],
       "Licznik, którego nie da się wyzerować, traci wartość diagnostyczną: nie "
       "da się odnieść zliczeń do konkretnego przedziału czasu.",
       "Po komendzie liczniki nadawania i odbioru są bliskie zera."),
    _c("WR-009", "SELF_TEST odpowiada wynikiem albo zgłoszeniem zajętości",
       Level.WRITE, ["common.yaml: common_practice_opcodes/SELF_TEST"],
       "Autotest może chwilowo wstrzymać pomiary, więc węzeł ma prawo odmówić "
       "w trakcie operacji krytycznej — ale musi odpowiedzieć.",
       "Odpowiedzią jest OK z maską wyników albo ERR_BUSY."),
    _c("WR-010",
       "Zapis bieżącej wartości parametru urządzenia jest przyjmowany",
       Level.WRITE, ["docs/integracja.md#6-aplikacja-firmware",
                     "common.yaml: universal_opcodes/WRITE_PARAM"],
       "Wartość, którą węzeł sam podał, mieści się w jego granicach. Odmowa "
       "oznacza błędnie porównywane granice — typowo u32 z granicą powyżej "
       "INT32_MAX porównany ze znakiem, przez co parametru nie da się ustawić "
       "żadną wartością. Tester zapisuje wartość właśnie odczytaną, więc "
       "nastawy się nie zmieniają.",
       "Dla każdego zapisywalnego parametru o id ≥ 0x10 (kalibracyjnych tylko "
       "przy CAL_LOCK = 0) zapis wartości bieżącej daje OK, a odczyt jej nie "
       "zmienia."),
]

# --------------------------------------------------------------------------- #
#  DIS — operacje nieodwracalne
# --------------------------------------------------------------------------- #
_DIS = [
    _c("DIS-001", "Węzeł nie odpowiada na rozgłoszeniowe SET_TIME_SYNC",
       Level.FULL,
       ["CONFORMANCE.md", "common.yaml: universal_opcodes/SET_TIME_SYNC"],
       "Odpowiedzi od wszystkich węzłów jednocześnie zalałyby magistralę, "
       "a nadawca nie miałby jak ich rozróżnić.",
       "Po rozgłoszeniu pod adres 0xFF nie przychodzi żadna odpowiedź."),
    _c("DIS-002", "Opcode wycofany zwraca ERR_UNKNOWN_CMD", Level.FULL,
       ["common.yaml: retired_opcodes", "docs/warstwy.md#numery-wycofane"],
       "Numery 0x0E–0x11 miały w profilach 0 i 1 inne znaczenia. Węzeł profilu "
       "2, który nadal na nie reaguje, przeniósł starą semantykę do nowego "
       "profilu. Kontrola jest wykonywana WYŁĄCZNIE wobec węzła, który zgłosił "
       "profil 2 — na węźle profilu 0 numer 0x11 to ENTER_BOOTLOADER, a 0x0E to "
       "SET_OUTPUT.",
       "Każdy z opcode'ów 0x0E, 0x0F, 0x10, 0x11 daje status 0x01."),
    _c("DIS-003", "Opcode z zakresu bootloadera zwraca ERR_UNKNOWN_CMD",
       Level.FULL, ["registry/opcode_ranges.yaml", "docs/bootloader.md"],
       "Zakres 0x70–0x7F należy do bootloadera i jest poza zasięgiem aplikacji. "
       "Aplikacja odpowiadająca na te numery może zostać pomylona "
       "z bootloaderem przez narzędzie flashujące.",
       "Opcode z zakresu bootloadera daje status 0x01 od działającej "
       "aplikacji."),
    _c("DIS-004", "SET_TIME ustawia zegar, a GET_TIME to potwierdza", Level.FULL,
       ["docs/komendy.md#set_time-0x0a-i-get_time-0x09"],
       "Kontrola drogi pozytywnej dla zegara. Zmienia stan węzła nieodwracalnie "
       "w tym sensie, że poprzedniego wskazania nie da się odtworzyć.",
       "Po zapisie odczyt zwraca ustawioną chwilę z dokładnością do sekundy."),
    _c("DIS-005", "SAVE_CONFIG kończy się powodzeniem", Level.FULL,
       ["common.yaml: universal_opcodes/SAVE_CONFIG"],
       "Zapis do pamięci nieulotnej. Nieodwracalny, bo nadpisuje poprzednią "
       "zawartość obszaru konfiguracji.",
       "Odpowiedzią jest status OK."),
    _c("DIS-006", "RESET z bajtem zabezpieczającym restartuje węzeł", Level.FULL,
       ["common.yaml: universal_opcodes/RESET"],
       "Kontrola drogi pozytywnej: węzeł ma odesłać potwierdzenie PRZED "
       "restartem, a po restarcie zgłosić zdarzenie BOOT i wrócić do "
       "odpowiadania.",
       "Po żądaniu przychodzi OK, potem zdarzenie BOOT, a następnie węzeł "
       "odpowiada na PING."),
    _c("DIS-007", "Po synchronizacji od hosta węzeł podaje hosta jako źródło",
       Level.FULL,
       ["common.yaml: universal_opcodes/SET_TIME_SYNC",
        "common.yaml: status_ext_layout", "docs/czas.md"],
       "Rozgłoszenie z DIS-001 niesie w ARG adres hosta (0xFE). Węzeł rewizji "
       "2.1 odnotowuje źródło i chwilę synchronizacji — inaczej host nie ma jak "
       "stwierdzić, od kogo i kiedy węzeł ma czas. Węzeł, który pomija ARG, "
       "zapisze tu 0x00.",
       "GET_STATUS_EXT po rozgłoszeniu podaje TIME_SOURCE 0xFE i TIME_AGE_S "
       "nie większe niż 5 s. Pomijane, gdy na magistrali nadaje inne źródło "
       "czasu albo węzeł jest wcześniejszej rewizji."),
]

# --------------------------------------------------------------------------- #
#  CAL — kalibracja torow liczona w wezle (rewizja 2.2, ADR 0010)
# --------------------------------------------------------------------------- #
_CAL = [
    _c("CAL-001", "Węzeł z CAL_POINT ma parametr CAL_DATE", Level.READONLY,
       ["common.yaml: universal_params/CAL_DATE", "docs/adr/0010-kalibracja-w-wezle.md"],
       "Data ostatniej kalibracji jest dla hosta generycznego jedynym śladem, "
       "czy i kiedy tor kalibrowano. Bez wspólnego numeru każdy węzeł chowa ją "
       "pod innym identyfikatorem.",
       "LIST_PARAMS zawiera 0x0D typu u32, zapisywalny, z flagą kalibracyjną."),
    _c("CAL-002", "CAL_POINT przy CAL_LOCK = 1 jest odrzucany", Level.WRITE,
       ["common.yaml: common_practice_opcodes/CAL_POINT",
        "common.yaml: universal_params/CAL_LOCK"],
       "Kalibracja zmienia metrologię węzła tak samo jak zapis współczynnika, "
       "więc podlega tej samej blokadzie. Tester wysyła tylko punkt A, który "
       "niczego nie zapisuje.",
       "Dla wszystkich kanałów z LIST_CHANNELS punkt A daje ERR_READONLY (tor kalibrowany) "
       "albo ERR_BAD_PARAM (pozostałe), co najmniej raz ERR_READONLY."),
    _c("CAL-003", "CAL_POINT dla wielkości spoza torów daje ERR_BAD_PARAM",
       Level.WRITE, ["common.yaml: common_practice_opcodes/CAL_POINT"],
       "Kolejność kontroli jest normatywna: błędny argument rozpoznaje się "
       "przed blokadą. Dzięki temu host odróżnia „nie ten tor” od „zablokowane” "
       "niezależnie od stanu CAL_LOCK.",
       "Punkt A z ARG 0x00 (wielkość zarezerwowana) daje ERR_BAD_PARAM."),
    _c("CAL-004", "Punkt B bez punktu A jest odrzucany", Level.FULL,
       ["common.yaml: common_practice_opcodes/CAL_POINT"],
       "Punkt B bez A policzyłby współczynniki z przypadkowej pary. Kontrola "
       "wymaga CAL_LOCK = 0 ustawionego przez operatora; tester robi migawkę "
       "parametrów kalibracyjnych i przywraca je po próbie.",
       "Punkt B pierwszego toru kalibrowanego daje ERR_NOT_READY, a parametry "
       "kalibracyjne się nie zmieniają."),
]

CHECKS: dict = {}
for _group in (_ID, _CAP, _CMD, _PAR, _SEN, _CHN, _ERR, _STR, _ADR, _TLM,
               _EVT, _SYN, _TIM, _WR, _CAL, _DIS):
    for _chk in _group:
        if _chk.id in CHECKS:
            raise AssertionError(f"Zduplikowany identyfikator kontroli: {_chk.id}")
        CHECKS[_chk.id] = _chk


def get(check_id: str) -> Check:
    try:
        return CHECKS[check_id]
    except KeyError:
        raise KeyError(
            f"Kontrola {check_id} nie ma wpisu w katalogu. Kazdy emitowany wynik "
            f"musi byc opisany w catalog.py — inaczej raport i manual testow "
            f"rozjezdzaja sie z programem.") from None


def by_group() -> dict:
    out: dict = {g: [] for g in GROUP_ORDER}
    for chk in CHECKS.values():
        out[chk.group].append(chk)
    return {g: v for g, v in out.items() if v}


def max_level_count(level: Level) -> int:
    """Ile kontroli jest osiagalnych na danym poziomie ingerencji."""
    return sum(1 for c in CHECKS.values() if c.level <= level)


# --------------------------------------------------------------------------- #
#  Wymagania, ktorych metoda czarnej skrzynki nie rozstrzyga
# --------------------------------------------------------------------------- #
#  Lista jawna, bo jej brak bylby najgrozniejsza wlasnoscia takiego narzedzia:
#  raport bez ani jednego FAIL czytaloby sie jako komplet zgodnosci, podczas gdy
#  czesc wymagan z CONFORMANCE.md po prostu nie ma obserwowalnego objawu na
#  magistrali. Kazda pozycja trafia do raportu jako pozycja do przegladu
#  recznego.
# --------------------------------------------------------------------------- #
NOT_TESTABLE = [
    ("Bufor ramki identyfikacyjnej jawnie wyzerowany przed wypełnieniem",
     "ID-010 wykrywa tylko tę postać usterki, która daje zmienną zawartość. "
     "Bufor z trwałymi śmieciami o stałej wartości przejdzie kontrolę.",
     "przegląd kodu firmware"),
    ("Nadawanie segmentu czeka na miejsce w kolejce zamiast porzucać ramkę",
     "STR-006 i CMD-013 wykrywają skutek pod obciążeniem, ale brak objawu przy "
     "lekkim ruchu nie dowodzi, że oczekiwanie jest zaimplementowane.",
     "przegląd kodu firmware"),
    ("Tryb FIFO skrzynek nadawczych włączony w sterowniku CAN (STM32: TransmitFifoPriority)",
     "STR-005 obserwuje skutek, nie ustawienie. Poprawna kolejność może "
     "wynikać z tego, że użyta była jedna skrzynka nadawcza.",
     "przegląd konfiguracji peryferium"),
    ("Asembler transferów po stronie HOSTA znosi kolejność inną niż nadana "
     "i nie skleja transferu niekompletnego",
     "Wymaganie dotyczy oprogramowania hosta, nie badanego węzła. Tester "
     "weryfikuje własny asembler testem własnym.",
     "test jednostkowy hosta"),
    ("Licznik sekwencji telemetrii indeksowany pozycją kanału, nie "
     "identyfikatorem wielkości",
     "TLM-005 wykrywa skutek (przeskok licznika) tylko wtedy, gdy numeracja "
     "kanałów sięga poza rozmiar tablicy w firmware.",
     "przegląd kodu firmware"),
    ("Numer wersji firmware podnoszony przed każdą budową",
     "Wymaganie procesowe. Tester odczytuje wersję i stempluje nią raport, "
     "ale nie ma jak sprawdzić, czy dwa różne obrazy nie zgłaszają tej samej.",
     "porównanie raportów archiwalnych"),
    ("Długość obrazu aplikacji jest wielokrotnością 8 B; narzędzie flashujące "
     "odrzuca obraz niezgodny z DEVICE_TYPE przed skasowaniem pamięci",
     "Wymagania dotyczą narzędzia flashującego i obrazu firmware, nie "
     "zachowania węzła na magistrali.",
     "przegląd narzędzia flashującego"),
    ("Każdy czujnik zadeklarowany w device.yaml ma pokrycie w sterownikach "
     "firmware",
     "SEN-002 i SEN-006 porównują odpowiedź węzła z rejestrem globalnym, ale "
     "device.yaml badanego węzła nie jest testerowi znany — z założenia, bo "
     "tester ma działać wobec węzła nieznanego typu.",
     "python tools/validate_ecosystem.py protocol/device.yaml"),
]
