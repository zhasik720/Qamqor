from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.exceptions import HTTPException

from .database import Base, ROOT, engine
from .routers import api, web
from .seed import seed_catalog


@asynccontextmanager
async def lifespan(_app):
    Base.metadata.create_all(engine)
    seed_catalog()
    yield


app = FastAPI(title="Qamqor дүкенінің API-і", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "app" / "static"), name="static")
app.include_router(api.router)
app.include_router(web.router)


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    from fastapi.exception_handlers import http_exception_handler

    if request.url.path.startswith("/api/") or request.url.path.startswith("/static/"):
        return await http_exception_handler(request, exc)
    return web.page(request, "error.html", status_code=exc.status_code, status=exc.status_code,
                    messages=[exc.detail])


@app.exception_handler(ValidationError)
@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc):
    if request.url.path.startswith("/api/"):
        detail = [
            {key: error[key] for key in ("type", "loc", "msg") if key in error}
            for error in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": jsonable_encoder(detail)})
    return web.page(request, "error.html", status_code=422, status=422,
                    messages=[web.format_validation(error) for error in exc.errors()])
