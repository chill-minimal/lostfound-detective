"""Application factory: wires the agents, storage and routers into a FastAPI app."""

from __future__ import annotations

import logging
import threading

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.agents.coordinator import Coordinator
from app.agents.detective import DetectiveAgent
from app.agents.intake import IntakeAgent
from app.agents.matcher import MatcherAgent
from app.agents.notifier import NotifierAgent
from app.agents.verifier import VerifierAgent
from app.agents.workflow import WorkflowError
from app.api import ROUTERS
from app.api.context import AppContext
from app.api.web import STATIC_DIR
from app.auth import GoogleTokenVerifier, TokenVerifier
from app.colleges import CollegeError, CollegeService
from app.config import Settings, get_settings
from app.guards import RequestIdMiddleware, SameOriginMiddleware, unexpected_error
from app.security import (
    BodySizeLimitMiddleware,
    RateLimiter,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
    content_security_policy,
)
from app.seed import backfill_embeddings, seed_demo
from app.services.firestore_store import FirestoreRepository
from app.services.images import CloudStorageImageStore, ImageStore, InMemoryImageStore
from app.services.llm import StructuredLLM, build_llm
from app.services.memory_store import InMemoryRepository
from app.services.repository import Repository

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("lostfound")


def build_coordinator(
    settings: Settings,
    repo: Repository | None = None,
    images: ImageStore | None = None,
    llm: StructuredLLM | None = None,
) -> Coordinator:
    """Wire the agents together. Tests pass in fakes; production uses Google Cloud."""
    if repo is None:
        repo = (
            FirestoreRepository(settings.project_id)
            if settings.storage_backend == "firestore"
            else InMemoryRepository()
        )
    if images is None:
        images = (
            CloudStorageImageStore(settings.bucket_name, settings.project_id)
            if settings.use_cloud_storage
            else InMemoryImageStore()
        )
    if llm is None:
        llm = build_llm(settings)
    return Coordinator(
        repo=repo,
        images=images,
        intake=IntakeAgent(llm),
        matcher=MatcherAgent(settings.match_threshold),
        verifier=VerifierAgent(llm),
        notifier=NotifierAgent(repo),
        detective=DetectiveAgent(llm),
    )


def prepare_data(ctx: AppContext) -> None:
    """Create the test college, seed demo items and backfill embeddings. Never fails startup."""
    try:
        ctx.colleges.ensure_demo()
        if not ctx.settings.seed_demo:
            return
        added = seed_demo(ctx.coordinator)
        if added:
            logger.info("Seeded %d demo reports", added)
        filled = backfill_embeddings(ctx.coordinator)
        if filled:
            logger.info("Backfilled %d semantic embeddings", filled)
    except Exception:
        logger.exception("Startup data preparation failed; continuing with an empty board")


async def _college_error(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=422)


async def _workflow_error(_: Request, exc: Exception) -> JSONResponse:
    status = exc.status_code if isinstance(exc, WorkflowError) else 500
    return JSONResponse({"detail": str(exc)}, status_code=status)


def create_app(
    settings: Settings | None = None,
    coordinator: Coordinator | None = None,
    *,
    background_startup: bool = True,
    verifier: TokenVerifier | None = None,
) -> FastAPI:
    """Build the app. Every dependency can be injected, so tests run fully in memory."""
    settings = settings or get_settings()
    coordinator = coordinator or build_coordinator(settings)
    if verifier is None and settings.google_client_id:
        verifier = GoogleTokenVerifier(settings.google_client_id)
    ctx = AppContext(
        settings=settings,
        coordinator=coordinator,
        colleges=CollegeService(coordinator.repo, settings.admin_emails),
        verifier=verifier,
    )

    app = FastAPI(
        title="Lost & Found Detective",
        version="1.1.0",
        description=(
            "Multi-agent lost & found recovery for campuses: Gemini intake, explainable matching, "
            "a detective review, ownership verification and a pickup-code handover."
        ),
        docs_url="/api/docs",
        redoc_url=None,
    )
    app.state.context = ctx
    app.add_middleware(RateLimitMiddleware, limiter=RateLimiter(settings.rate_limit_per_minute))
    # Room for the largest photo plus the form fields and multipart framing.
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_upload_bytes + 64 * 1024)
    app.add_middleware(SecurityHeadersMiddleware, csp=content_security_policy(sign_in=ctx.sign_in_enabled))
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(SameOriginMiddleware)
    app.add_middleware(RequestIdMiddleware)
    app.add_exception_handler(CollegeError, _college_error)
    app.add_exception_handler(WorkflowError, _workflow_error)
    app.add_exception_handler(Exception, unexpected_error)
    for router in ROUTERS:
        app.include_router(router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    if background_startup and settings.seed_demo:
        threading.Thread(target=prepare_data, args=(ctx,), name="startup-prep", daemon=True).start()
    else:
        prepare_data(ctx)
    return app


app = create_app()
