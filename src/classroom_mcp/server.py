"""MCP stdio transport, independent of any particular agent host."""
from mcp.server.fastmcp import FastMCP
from google.auth.transport.requests import AuthorizedSession
from .auth import load_credentials
from .classroom import ClassroomClient

mcp = FastMCP("classroom-privacy-mcp")


def _client():
    return ClassroomClient(AuthorizedSession(load_credentials()))


@mcp.tool()
def list_courses(page_size: int = 50, page_token: str | None = None) -> dict:
    """Elenca una pagina di ID e stati dei corsi accessibili; usa next_page_token per continuare."""
    return _client().list_courses(page_size, page_token)


@mcp.tool()
def list_materials(course_id: str, page_size: int = 50, page_token: str | None = None) -> dict:
    """Elenca metadati strutturati dei materiali pubblicati di un corso, senza testi né allegati."""
    return _client().list_materials(course_id, page_size, page_token)


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
