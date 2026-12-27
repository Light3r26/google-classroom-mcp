"""MCP stdio transport, independent of any particular agent host.

Every tool result passes through the projections in ``privacy.py`` before
reaching the agent: raw Google IDs, page tokens and topic IDs never leave
this process. Errors raised by the client/auth layers are already generic
and chain-free; anything unexpected is replaced with a generic message.
"""
from mcp.server.fastmcp import FastMCP
from google.auth.transport.requests import AuthorizedSession
from .auth import is_configured, load_credentials
from .classroom import ClassroomClient
from .privacy import project_courses, project_materials, project_status, resolve_course_id, resolve_page_token

mcp = FastMCP("classroom-privacy-mcp")

_GENERIC_ERROR = "Impossibile leggere Google Classroom. Controlla rete e autenticazione."


def _client():
    return ClassroomClient(AuthorizedSession(load_credentials()))


@mcp.tool()
def get_setup_status() -> dict:
    """Controlla se l'autenticazione locale e' configurata. Restituisce solo il booleano configured: mai percorso del token, account o scope, e non contatta Google."""
    return project_status(is_configured())


@mcp.tool()
def list_courses(page_size: int = 50, page_token: str | None = None) -> dict:
    """Elenca una pagina di corsi accessibili: per ognuno un course_id opaco e lo stato. Passa course_id a list_materials e next_page_token alla chiamata successiva per continuare; gli handle scadono al riavvio del server."""
    raw_page_token = resolve_page_token(page_token)
    try:
        return project_courses(_client().list_courses(page_size, raw_page_token))
    except (ValueError, RuntimeError):
        raise
    except Exception:
        raise RuntimeError(_GENERIC_ERROR) from None


@mcp.tool()
def list_materials(course_id: str, page_size: int = 50, page_token: str | None = None) -> dict:
    """Elenca i metadati dei materiali pubblicati di un corso, senza testi ne' allegati: material_id e topic_id opachi, stato e data di aggiornamento. course_id e' l'handle restituito da list_courses (o un ID fornito esplicitamente dall'utente)."""
    raw_course_id = resolve_course_id(course_id)
    raw_page_token = resolve_page_token(page_token)
    try:
        return project_materials(_client().list_materials(raw_course_id, page_size, raw_page_token))
    except (ValueError, RuntimeError):
        raise
    except Exception:
        raise RuntimeError(_GENERIC_ERROR) from None


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
