"""Only fixed Classroom endpoints and strictly projected structured fields."""
import re
from urllib.parse import quote

BASE_URL = "https://classroom.googleapis.com/v1"
COURSE_FIELDS = "nextPageToken,courses(id,courseState)"
MATERIAL_FIELDS = "nextPageToken,courseWorkMaterial(id,state,updateTime,topicId)"
IDENTIFIER = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def _filtered(items, allowed):
    return [{key: item[key] for key in allowed if key in item} for item in items if isinstance(item, dict)]


class ClassroomClient:
    def __init__(self, session):
        self.session = session

    def _get(self, path, params):
        try:
            response = self.session.get(BASE_URL + path, params=params, timeout=20, allow_redirects=False)
        except Exception as exc:
            raise RuntimeError("Impossibile contattare Google Classroom. Controlla rete e autenticazione.") from exc
        if response.status_code != 200:
            raise RuntimeError(f"Google Classroom ha risposto con HTTP {response.status_code}. Verifica permessi, API e configurazione OAuth.")
        try:
            data = response.json()
        except ValueError as exc:
            raise RuntimeError("Risposta Google Classroom non valida.") from exc
        if not isinstance(data, dict):
            raise RuntimeError("Risposta Google Classroom non valida.")
        return data

    def list_courses(self, page_size=50, page_token=None):
        params = {"fields": COURSE_FIELDS, "pageSize": _page_size(page_size)}
        if page_token:
            params["pageToken"] = page_token
        data = self._get("/courses", params)
        return {"courses": _filtered(data.get("courses", []), ("id", "courseState")), "next_page_token": data.get("nextPageToken")}

    def list_materials(self, course_id, page_size=50, page_token=None):
        if not isinstance(course_id, str) or not IDENTIFIER.fullmatch(course_id):
            raise ValueError("course_id non valido: usa un ID restituito da list_courses.")
        params = {"fields": MATERIAL_FIELDS, "pageSize": _page_size(page_size), "courseWorkMaterialStates": "PUBLISHED"}
        if page_token:
            params["pageToken"] = page_token
        data = self._get("/courses/" + quote(course_id, safe="") + "/courseWorkMaterials", params)
        return {"materials": _filtered(data.get("courseWorkMaterial", []), ("id", "state", "updateTime", "topicId")), "next_page_token": data.get("nextPageToken")}


def _page_size(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 100:
        raise ValueError("page_size deve essere un intero tra 1 e 100.")
    return value
