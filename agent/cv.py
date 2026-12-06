"""CV en PDF servido por la propia app, para derivar ahí cuando el agente falla."""
import os
from pathlib import Path

from starlette.requests import Request
from starlette.responses import FileResponse

CV_FILE = Path(__file__).parent / "static" / "cv.pdf"
CV_ROUTE = "/cv.pdf"


def cv_url() -> str:
    """URL pública del CV: VITAE_CV_URL si está definida; si no, la ruta servida por esta app."""
    explicit = os.getenv("VITAE_CV_URL")
    if explicit:
        return explicit
    protocol = os.getenv("VITAE_A2A_PROTOCOL", "http")
    host = os.getenv("VITAE_A2A_HOST", "localhost")
    # En Cloud Run (https) el host público no lleva puerto.
    port = f":{os.getenv('PORT', '8000')}" if protocol == "http" else ""
    return f"{protocol}://{host}{port}{CV_ROUTE}"


async def serve_cv(request: Request) -> FileResponse:
    return FileResponse(CV_FILE, media_type="application/pdf", filename="CV Franco Marsico.pdf")
