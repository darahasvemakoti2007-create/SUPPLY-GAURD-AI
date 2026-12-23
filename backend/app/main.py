
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.admin import router as admin_router
from app.api.assistant import router as assistant_router
from app.api.auth import router as auth_router
from app.api.geographic import router as geographic_router
from app.api.ml import router as ml_router
from app.api.network import router as network_router
from app.api.recommendations import router as recommendations_router
from app.api.reports import router as reports_router
from app.api.simulation import router as simulation_router
from app.api.simulations_history import router as simulations_history_router
from app.api.suppliers import router as suppliers_router
from app.core.config import settings
from app.db.database import configure_database
from app.services.graph_service import load_supply_chain_graph

logger = logging.getLogger("supplyguard.api")
if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize SQLite session factory and load shared supply-chain graph on startup."""
    configure_database(settings.database_url)
    app.state.graph = load_supply_chain_graph(settings.data_dir)
    print(
        f"SUPPLYGUARD graph loaded: "
        f"{app.state.graph.number_of_nodes()} nodes, "
        f"{app.state.graph.number_of_edges()} edges"
    )
    yield
    print("SUPPLYGUARD API shutting down.")


app = FastAPI(
    title="SUPPLYGUARD AI",
    description="AI-Powered Supply Chain Risk Intelligence & Resilience Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=()")
    return response


app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(network_router)
app.include_router(ml_router)
app.include_router(simulation_router)
app.include_router(simulations_history_router)
app.include_router(recommendations_router)
app.include_router(geographic_router)
app.include_router(reports_router)
app.include_router(assistant_router)
app.include_router(suppliers_router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Return a clean JSON 500 response without leaking stack traces or internal paths."""
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "detail": "An internal server error occurred.",
            "data_origin": "synthetic",
            "is_synthetic": True,
        },
    )


@app.get("/")
def root():
    return {
        "name": "SUPPLYGUARD AI",
        "message": "Supply Chain Risk Intelligence API is running.",
        "version": "1.0.0",
    }


@app.get("/api/v1/health")
def health_check():
    return {
        "status": "healthy",
        "service": "SUPPLYGUARD AI API",
    }
