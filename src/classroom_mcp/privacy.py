"""Confine privacy tra il client interno e l'agente MCP.

Il server gira in locale, ma i risultati dei tool entrano nel contesto
dell'agente e possono raggiungere il provider del modello. Per questo nessun
payload interno arriva grezzo a un tool: ogni risultato passa prima per le
proiezioni di questo modulo, che sono allowlist *fail-closed* (un campo viene
inoltrato solo se elencato esplicitamente qui, con il tipo e il formato
attesi; campi nuovi, sconosciuti o annidati vengono scartati per impostazione
predefinita).

In particolare non raggiungono mai l'agente:

- gli ID grezzi di corso, materiale e argomento (`id`, `topicId`): sono
  sostituiti da handle opachi validi per la durata del processo del server;
  l'associazione di un account a un corso e i raggruppamenti per argomento
  restano correlabili solo tramite gli handle, non tramite gli identificativi
  assegnati da Google;
- il `nextPageToken` grezzo di Google: sostituito da un handle opaco; un
  token non emesso da questo processo non viene accettato (niente passthrough
  per i cursori di paginazione);
- titoli, descrizioni, nomi, allegati e link: il client non li richiede
  nemmeno (nessun testo libero), quindi qui non esistono campi da ripulire;
- nome, e-mail e altri dati di profilo dell'account: non vengono mai
  richiesti (nessun endpoint di profilo e nessuno scope in tal senso), quindi
  il server non apprende termini identitari da redigere. Le stringhe
  strutturate conservate (stati, orari) sono comunque ripulite da e-mail,
  codici fiscali, URL e percorsi home come difesa in profondita';
- il percorso del file token e il suo contenuto: `get_setup_status`
  restituisce solo il booleano `configured`.

Gli handle sono casuali, non reversibili e scadono con il processo: un
`course_id` ricevuto da `list_courses` puo' essere passato a `list_materials`,
ma dopo un riavvio del server va ripetuta la chiamata di elenco. Per
compatibilita' un `course_id` grezzo fornito esplicitamente dall'utente (per
esempio copiato dall'URL di Classroom) viene accettato dopo validazione del
formato, come gia' avviene in teams-mcp per gli ID grezzi; i cursori di
paginazione non sono invece mai accettati grezzi perche' nessun utente li
fornisce a mano.

Rischio residuo dichiarato: handle, stati e orari di aggiornamento sono
metadati che, associati all'account, possono permettere correlazioni;
l'anonimato assoluto non e' garantito. Gli scope concessi a Google restano
piu' ampi delle singole chiamate implementate.
"""

import re
import secrets
import threading
from collections import OrderedDict

REDACTED = "[omesso]"

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_FISCAL_CODE_RE = re.compile(
    r"\b[A-Za-z]{6}[0-9]{2}[A-Za-z][0-9]{2}[A-Za-z][0-9]{3}[A-Za-z]\b"
)
_URL_RE = re.compile(r"https?://[^\s\"']+")
_HOME_PATH_RE = re.compile(r"/(?:home|Users)/[^\s:\"']+")
_ENUM_RE = re.compile(r"[A-Z_]{1,64}\Z")
_TIMESTAMP_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})\Z"
)
_RAW_COURSE_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
_KNOWN_PREFIXES = ("course-", "material-", "topic-", "page-")

_INVALID_COURSE_ID = "course_id non valido: usa un ID restituito da list_courses."
_INVALID_PAGE_TOKEN = (
    "page_token non valido o scaduto: ripeti la chiamata precedente "
    "senza page_token e usa il nuovo next_page_token restituito."
)


def scrub_text(value):
    """Rimuove da una stringa libera cio' che non deve raggiungere l'agente."""
    if not isinstance(value, str):
        return value
    value = _URL_RE.sub(REDACTED, value)
    value = _HOME_PATH_RE.sub(REDACTED, value)
    value = _EMAIL_RE.sub(REDACTED, value)
    value = _FISCAL_CODE_RE.sub(REDACTED, value)
    return value


class _HandleRegistry:
    """Mappa handle opachi -> valori interni, con scadenza per sfratto FIFO.

    Con ``dedup=True`` lo stesso valore riceve sempre lo stesso handle nel
    processo: cosi' i materiali dello stesso argomento e i corsi elencati due
    volte restano raggruppabili senza esporre gli ID grezzi di Google.
    """

    def __init__(self, limit=10000):
        self._limit = limit
        self._values = OrderedDict()
        self._handles = {}
        self._lock = threading.Lock()

    def register(self, prefix, value, dedup=False):
        with self._lock:
            key = (prefix, value)
            if dedup and key in self._handles:
                return self._handles[key]
            handle = f"{prefix}-{secrets.token_urlsafe(18)}"
            self._values[handle] = value
            if dedup:
                self._handles[key] = handle
            while len(self._values) > self._limit:
                old_handle, old_value = self._values.popitem(last=False)
                self._handles.pop((old_handle.split("-", 1)[0], old_value), None)
            return handle

    def resolve(self, prefix, handle):
        with self._lock:
            return self._values.get(handle)

    def clear(self):
        with self._lock:
            self._values.clear()
            self._handles.clear()


_registry = _HandleRegistry()


def clear_handles():
    _registry.clear()


def resolve_course_id(value):
    """Handle `course-...` -> ID grezzo interno.

    Un ID grezzo (fornito esplicitamente dall'utente) passa invariato dopo la
    validazione del formato; handle di altro tipo o sconosciuti vengono
    rifiutati fail-closed. Il messaggio di errore non ripete mai il valore.
    """
    if isinstance(value, str) and value.startswith("course-"):
        raw = _registry.resolve("course", value)
        if raw is not None:
            return raw
        raise ValueError(_INVALID_COURSE_ID)
    if isinstance(value, str) and value.startswith(_KNOWN_PREFIXES):
        raise ValueError(_INVALID_COURSE_ID)
    if isinstance(value, str) and _RAW_COURSE_ID_RE.fullmatch(value):
        return value
    raise ValueError(_INVALID_COURSE_ID)


def resolve_page_token(value):
    """Handle `page-...` -> nextPageToken grezzo interno; nessun passthrough."""
    if value is None:
        return None
    if isinstance(value, str) and value.startswith("page-"):
        raw = _registry.resolve("page", value)
        if raw is not None:
            return raw
    raise ValueError(_INVALID_PAGE_TOKEN)


def _enum(value):
    """Solo stringhe_enum-like maiuscole (ACTIVE, PUBLISHED, ...), ripulite."""
    if isinstance(value, str) and _ENUM_RE.fullmatch(value):
        return scrub_text(value)
    return None


def _timestamp(value):
    """Solo timestamp RFC 3339, ripuliti; qualunque altra forma e' scartata."""
    if isinstance(value, str) and _TIMESTAMP_RE.fullmatch(value):
        return scrub_text(value)
    return None


def _handle(prefix, value):
    if isinstance(value, str) and value:
        return _registry.register(prefix, value, dedup=True)
    return None


def project_status(configured):
    """Esito di setup: solo il booleano, mai percorso/token/scope/account."""
    return {"configured": bool(configured)}


def project_courses(result):
    """Corsi visibili all'agente: handle opaco e stato, niente ID Google grezzi."""
    courses = []
    for item in (result.get("courses") or []) if isinstance(result, dict) else []:
        if not isinstance(item, dict):
            continue
        entry = {}
        course_handle = _handle("course", item.get("id"))
        if course_handle is not None:
            entry["course_id"] = course_handle
        state = _enum(item.get("courseState"))
        if state is not None:
            entry["course_state"] = state
        if entry:
            courses.append(entry)
    next_page_token = None
    if isinstance(result, dict):
        raw_token = result.get("next_page_token")
        if isinstance(raw_token, str) and raw_token:
            next_page_token = _registry.register("page", raw_token)
    return {"courses": courses, "next_page_token": next_page_token}


def project_materials(result):
    """Materiali visibili all'agente: handle opachi, stato e aggiornamento.

    Titoli, descrizioni, allegati, link e campi anagrafici non sono nemmeno
    presenti nel payload interno e comunque non sono in allowlist.
    """
    materials = []
    for item in (result.get("materials") or []) if isinstance(result, dict) else []:
        if not isinstance(item, dict):
            continue
        entry = {}
        material_handle = _handle("material", item.get("id"))
        if material_handle is not None:
            entry["material_id"] = material_handle
        state = _enum(item.get("state"))
        if state is not None:
            entry["state"] = state
        updated = _timestamp(item.get("updateTime"))
        if updated is not None:
            entry["update_time"] = updated
        topic_handle = _handle("topic", item.get("topicId"))
        if topic_handle is not None:
            entry["topic_id"] = topic_handle
        if entry:
            materials.append(entry)
    next_page_token = None
    if isinstance(result, dict):
        raw_token = result.get("next_page_token")
        if isinstance(raw_token, str) and raw_token:
            next_page_token = _registry.register("page", raw_token)
    return {"materials": materials, "next_page_token": next_page_token}
