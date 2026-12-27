"""Only fixed Classroom endpoints and strictly projected structured fields.

This internal client is the first filter: it asks Google for a fixed
allowlist of fields (``fields`` parameter) and keeps only scalar values of
the allowed keys, so a nested object or array returned under an allowed key
can never pass through. The agent-facing projection with opaque handles is
in ``privacy.py``; this layer stays internal and its payloads are never
returned by a tool as-is.
"""
import re
from urllib.parse import quote

BASE_URL = "https://classroom.googleapis.com/v1"
COURSE_FIELDS = "nextPageToken,courses(id,courseState)"
MATERIAL_FIELDS = "nextPageToken,courseWorkMaterial(id,state,updateTime,topicId)"
IDENTIFIER = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def _filtered(items, allowed):
    projected = []
    for item in items:
        if not isinstance(item, dict):
            continue
        entry = {}
        for key in allowed:
            value = item.get(key)
            # Defence in depth: only scalars survive. A dict/list under an
            # allowed key (API change, malformed response) is dropped, never
            # forwarded: nested values could carry names or e-mails.
            if isinstance(value, (str, int, float, bool)) or value is None:
                if value is not None:
                    entry[key] = value
        projected.append(entry)
    return projected


def _collection(data, key):
    value = data.get(key, [])
    if not isinstance(value, list):
        # Fail closed: a malformed payload must not masquerade as an
        # empty-but-valid result.
        raise RuntimeError("Risposta Google Classroom non valida.")
    return value


def _page_token(data):
    value = data.get("nextPageToken")
    return value if isinstance(value, str) and value else None


class ClassroomClient:
    def __init__(self, session):
        self.session = session

    def _get(self, path, params):
        try:
            response = self.session.get(BASE_URL + path, params=params, timeout=20, allow_redirects=False)
        except Exception:
            # No chaining: transport errors embed the request (raw course ID,
            # page token); they must not reach the agent or shared logs.
            raise RuntimeError("Impossibile contattare Google Classroom. Controlla rete e autenticazione.") from None
        if response.status_code != 200:
            raise RuntimeError(f"Google Classroom ha risposto con HTTP {response.status_code}. Verifica permessi, API e configurazione OAuth.")
        try:
            data = response.json()
        except ValueError:
            raise RuntimeError("Risposta Google Classroom non valida.") from None
        if not isinstance(data, dict):
            raise RuntimeError("Risposta Google Classroom non valida.")
        return data

    def list_courses(self, page_size=50, page_token=None):
        params = {"fields": COURSE_FIELDS, "pageSize": _page_size(page_size)}
        if page_token:
            params["pageToken"] = page_token
        data = self._get("/courses", params)
        return {"courses": _filtered(_collection(data, "courses"), ("id", "courseState")), "next_page_token": _page_token(data)}

    def list_materials(self, course_id, page_size=50, page_token=None):
        if not isinstance(course_id, str) or not IDENTIFIER.fullmatch(course_id):
            raise ValueError("course_id non valido: usa un ID restituito da list_courses.")
        params = {"fields": MATERIAL_FIELDS, "pageSize": _page_size(page_size), "courseWorkMaterialStates": "PUBLISHED"}
        if page_token:
            params["pageToken"] = page_token
        data = self._get("/courses/" + quote(course_id, safe="") + "/courseWorkMaterials", params)
        return {"materials": _filtered(_collection(data, "courseWorkMaterial"), ("id", "state", "updateTime", "topicId")), "next_page_token": _page_token(data)}


def _page_size(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 100:
        raise ValueError("page_size deve essere un intero tra 1 e 100.")
    return value
