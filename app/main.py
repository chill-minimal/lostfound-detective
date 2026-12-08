"""FastAPI application: HTTP API plus the static web client."""

from __future__ import annotations

import logging
import threading
import time
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.agents.coordinator import Access, Coordinator, NewReport, WorkflowError
from app.agents.detective import DetectiveAgent
from app.agents.intake import IntakeAgent
from app.agents.matcher import MatcherAgent
from app.agents.notifier import NotifierAgent
from app.agents.verifier import VerifierAgent
from app.auth import GoogleTokenVerifier, TokenVerifier, User
from app.colleges import DEMO_COLLEGE_ID, College, CollegeError, CollegeService, Member, Role, college_of
from app.campus import ZONES, is_known_zone
from app.config import Settings, get_settings
from app.models import Category, Match, MatchStatus, Report, ReportKind, ReportPublic, ReportStatus, utc_now
from app.schemas import (
    AnswersIn,
    ClaimStarted,
    HandoverIn,
    Health,
    AdminReport,
    CollegeCreated,
    CollegeIn,
    CollegeView,
    Insights,
    JoinIn,
    MatchView,
    Me,
    Meta,
    MyReport,
    OwnerReport,
    ReportCreated,
    Stats,
    VerificationOut,
    ZoneActivity,
)
from app.security import RateLimiter, RateLimitMiddleware, SecurityHeadersMiddleware
from app.seed import backfill_embeddings, seed_demo
from app.services.images import (
    CloudStorageImageStore,
    ImageRejected,
    ImageStore,
    InMemoryImageStore,
    detect_image_type,
)
from app.services.llm import StructuredLLM, build_llm
from app.services.repository import FirestoreRepository, InMemoryRepository, Repository
from app.text import clean

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("lostfound")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
MAX_REPORT_AGE = timedelta(days=60)
STATS_TTL_SECONDS = 15.0
BOARD_LIMIT = 60

TrackingCode = Annotated[str | None, Header(alias="X-Tracking-Code", max_length=64)]
BearerHeader = Annotated[str | None, Header(alias="Authorization", max_length=4096)]


def current_user(request: Request, authorization: BearerHeader = None) -> User | None:
    """The signed-in Google user, None when anonymous; 401 for a bad or expired token."""
    if not authorization:
        return None
    verifier: TokenVerifier | None = request.app.state.verifier
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token or verifier is None:
        raise HTTPException(401, "Sign in again to continue.")
    user = verifier.verify(token.strip())
    if user is None:
        raise HTTPException(401, "Your sign-in has expired. Please sign in again.")
    return user


CurrentUser = Annotated[User | None, Depends(current_user)]


def _owner_match(viewer: Report, match: Match, other: Report) -> MatchView:
    """Match as its owner sees it: a verified owner keeps their pickup code and collection point."""
    view = MatchView.of(match, other)
    if viewer.kind is ReportKind.LOST and match.status is MatchStatus.VERIFIED:
        where = f"{other.zone}" + (f" — {other.location_detail}" if other.location_detail else "")
        view = view.model_copy(update={"pickup_code": match.pickup_code, "handover_location": where})
    return view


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


def create_app(
    settings: Settings | None = None,
    coordinator: Coordinator | None = None,
    background_startup: bool = True,
    verifier: TokenVerifier | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    coordinator = coordinator or build_coordinator(settings)
    ai_enabled = coordinator.intake.uses_ai
    if verifier is None and settings.google_client_id:
        verifier = GoogleTokenVerifier(settings.google_client_id)
    sign_in_enabled = verifier is not None
    sign_in_required = sign_in_enabled and settings.require_sign_in
    app_verifier = verifier

    def access_of(tracking_code: str | None, user: User | None) -> Access:
        return Access(token=tracking_code or "", user_sub=user.sub if user else "")

    app = FastAPI(
        title="Lost & Found Detective",
        version="1.0.0",
        description="Multi-agent lost & found recovery for campuses.",
        docs_url="/api/docs",
        redoc_url=None,
    )
    app.state.verifier = app_verifier
    app.add_middleware(RateLimitMiddleware, limiter=RateLimiter(settings.rate_limit_per_minute))
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    colleges = CollegeService(coordinator.repo, settings.admin_emails)

    def prepare() -> None:
        """Seed demo data and backfill embeddings without delaying the first response."""
        try:
            colleges.ensure_demo()
            added = seed_demo(coordinator)
            if added:
                logger.info("Seeded %d demo reports", added)
            filled = backfill_embeddings(coordinator)
            if filled:
                logger.info("Backfilled %d semantic embeddings", filled)
        except Exception:
            logger.exception("Demo seeding failed; continuing with an empty board")

    if not settings.seed_demo:
        colleges.ensure_demo()
    elif settings.seed_demo:
        if background_startup:
            threading.Thread(target=prepare, name="startup-prep", daemon=True).start()
        else:
            prepare()

    stats_cache: dict[str, tuple[float, Stats]] = {}
    insights_cache: dict[str, tuple[float, Insights]] = {}

    def invalidate_caches() -> None:
        stats_cache.clear()
        insights_cache.clear()

    def view_of(college: College) -> CollegeView:
        return CollegeView(id=college.id, name=college.name, code=college.code)

    def scope_of(user: User | None) -> str:
        """Which college's data a request sees: the user's own, or the demo campus."""
        member = colleges.membership(user)
        return member.college_id if member else DEMO_COLLEGE_ID

    def cached(cache: dict, key: str, build):  # noqa: ANN001, ANN202
        hit = cache.get(key)
        if hit and time.monotonic() - hit[0] < STATS_TTL_SECONDS:
            return hit[1]
        fresh = build()
        cache[key] = (time.monotonic(), fresh)
        return fresh

    @app.exception_handler(CollegeError)
    async def college_error(_: Request, exc: CollegeError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(WorkflowError)
    async def workflow_error(_: Request, exc: WorkflowError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=exc.status_code)

    # ------------------------------------------------------------- read APIs
    @app.get("/api/health", response_model=Health, include_in_schema=False)
    def health() -> Health:
        return Health(status="ok", time=utc_now())

    @app.get("/api/meta", response_model=Meta)
    def meta() -> Meta:
        return Meta(
            zones=list(ZONES),
            categories=[c.value for c in Category],
            ai_enabled=ai_enabled,
            google_client_id=settings.google_client_id if sign_in_enabled else "",
            sign_in_required=sign_in_required,
        )

    @app.get("/api/me", response_model=Me)
    def me(user: CurrentUser) -> Me:
        if user is None:
            raise HTTPException(401, "Not signed in.")
        member = colleges.membership(user)
        college = coordinator.repo.get_college(member.college_id) if member else None
        return Me(
            email=user.email,
            name=user.name,
            picture=user.picture,
            college=view_of(college) if college else None,
            role=member.role.value if member else None,
            super_admin=colleges.is_super(user),
        )

    @app.post("/api/me/college", response_model=Me)
    def join_college(body: JoinIn, user: CurrentUser) -> Me:
        if user is None:
            raise HTTPException(401, "Sign in first.")
        colleges.join(user, body.code)
        invalidate_caches()
        return me(user)

    @app.get("/api/me/reports", response_model=list[MyReport])
    def my_reports(user: CurrentUser) -> list[MyReport]:
        if user is None:
            raise HTTPException(401, "Sign in to see your reports.")
        return [
            MyReport(
                report=ReportPublic.of(report),
                matches=len(matches),
                verified=any(m.status is MatchStatus.VERIFIED for m in matches),
                returned=report.status is ReportStatus.RESOLVED,
            )
            for report, matches in coordinator.reports_of(user.sub)
        ]

    @app.get("/api/stats", response_model=Stats)
    def stats(user: CurrentUser) -> Stats:
        college_id = scope_of(user)
        return cached(stats_cache, college_id, lambda: Stats(**coordinator.repo.stats(college_id)))

    @app.get("/api/insights", response_model=Insights)
    def insights(user: CurrentUser) -> Insights:
        """Where things go missing: open reports per campus zone, plus category mix."""
        college_id = scope_of(user)
        return cached(insights_cache, college_id, lambda: build_insights(college_id))

    def build_insights(college_id: str) -> Insights:
        counts = {zone: {ReportKind.LOST: 0, ReportKind.FOUND: 0} for zone in ZONES}
        categories: Counter[str] = Counter()
        for kind in ReportKind:
            for report in coordinator.repo.active_reports(kind, college_id):
                if report.zone in counts:
                    counts[report.zone][kind] += 1
                categories[report.attributes.category.value] += 1
        zones = [
            ZoneActivity(name=z, x=ZONES[z][0], y=ZONES[z][1], lost=c[ReportKind.LOST], found=c[ReportKind.FOUND])
            for z, c in counts.items()
        ]
        busiest = max(zones, key=lambda z: z.lost + z.found)
        return Insights(
            zones=zones,
            categories=dict(categories.most_common()),
            hotspot=busiest.name if busiest.lost + busiest.found else None,
        )

    @app.get("/api/board", response_model=list[ReportPublic])
    def board(
        user: CurrentUser,
        kind: ReportKind = ReportKind.FOUND,
        category: Category | None = None,
        zone: Annotated[str, Query(max_length=40)] = "",
        q: Annotated[str, Query(max_length=60)] = "",
    ) -> list[ReportPublic]:
        needle = q.strip().lower()
        items = []
        for report in coordinator.repo.active_reports(kind, scope_of(user)):
            if report.status is not ReportStatus.OPEN:
                continue
            if category and report.attributes.category is not category:
                continue
            if zone and report.zone != zone:
                continue
            haystack = f"{report.attributes.title} {report.description} {' '.join(report.attributes.keywords)}"
            if needle and needle not in haystack.lower():
                continue
            items.append(ReportPublic.of(report))
            if len(items) >= BOARD_LIMIT:
                break
        return items

    @app.get("/api/reports/{report_id}", response_model=OwnerReport)
    def owner_report(report_id: str, user: CurrentUser, tracking_code: TrackingCode = None) -> OwnerReport:
        view = coordinator.owner_view(report_id, access_of(tracking_code, user))
        return OwnerReport(
            report=ReportPublic.of(view.report),
            contact_name=view.report.contact_name,
            matches=[_owner_match(view.report, m, other) for m, other in view.matches],
            notifications=view.notifications,
            trace=view.report.trace,
        )

    @app.get("/api/reports/{report_id}/image", include_in_schema=False)
    def report_image(report_id: str) -> Response:
        report = coordinator.repo.get_report(report_id)
        if report is None or report.image_id is None:
            raise HTTPException(404, "Image not found.")
        stored = coordinator.images.get(report.image_id)
        if stored is None:
            raise HTTPException(404, "Image not found.")
        data, mime = stored
        return Response(data, media_type=mime, headers={"Cache-Control": "private, max-age=3600"})

    # ------------------------------------------------------------ write APIs
    @app.post("/api/reports", response_model=ReportCreated, status_code=201)
    async def create_report(
        kind: Annotated[ReportKind, Form()],
        description: Annotated[str, Form(min_length=10, max_length=1000)],
        zone: Annotated[str, Form(max_length=40)],
        occurred_at: Annotated[datetime, Form()],
        contact_name: Annotated[str, Form(min_length=2, max_length=60)],
        location_detail: Annotated[str, Form(max_length=120)] = "",
        private_details: Annotated[str, Form(max_length=500)] = "",
        image: Annotated[UploadFile | None, File()] = None,
        user: CurrentUser = None,
    ) -> ReportCreated:
        if sign_in_required and user is None:
            raise HTTPException(401, "Sign in with Google to file a report.")
        member = colleges.membership(user)
        if sign_in_required and member is None:
            raise HTTPException(403, "Enter your college code before filing a report.")
        if not is_known_zone(zone):
            raise HTTPException(422, "Please choose a campus location from the list.")
        when = occurred_at if occurred_at.tzinfo else occurred_at.replace(tzinfo=UTC)
        now = utc_now()
        if when > now + timedelta(hours=1) or when < now - MAX_REPORT_AGE:
            raise HTTPException(422, "The date must be within the last 60 days.")
        secret = clean(private_details, 500)
        if kind is ReportKind.FOUND and len(secret) < 8:
            raise HTTPException(422, "Add a hidden detail only the owner would know (at least 8 characters).")

        data: bytes | None = None
        mime: str | None = None
        if image is not None and image.filename:
            data = await image.read(settings.max_upload_bytes + 1)
            try:
                mime = detect_image_type(data, settings.max_upload_bytes)
            except ImageRejected as exc:
                raise HTTPException(422, str(exc)) from exc

        result = coordinator.submit_report(
            NewReport(
                kind=kind,
                description=clean(description, 1000),
                zone=zone,
                occurred_at=when,
                contact_name=clean(contact_name, 60),
                location_detail=clean(location_detail, 120),
                private_details=secret,
                owner_sub=user.sub if user else "",
                owner_email=user.email if user else "",
                college_id=member.college_id if member else DEMO_COLLEGE_ID,
            ),
            image=data,
            mime_type=mime,
        )
        invalidate_caches()
        pairs = []
        for match in result.matches:
            other_id = match.found_id if kind is ReportKind.LOST else match.lost_id
            other = coordinator.repo.get_report(other_id)
            if other is not None:
                pairs.append(MatchView.of(match, other))
        return ReportCreated(
            report=ReportPublic.of(result.report),
            tracking_code=result.token,
            matches=pairs,
            trace=result.report.trace,
        )

    @app.post("/api/matches/{match_id}/claim", response_model=ClaimStarted)
    def start_claim(match_id: str, user: CurrentUser, tracking_code: TrackingCode = None) -> ClaimStarted:
        questions = coordinator.start_claim(match_id, access_of(tracking_code, user))
        return ClaimStarted(match_id=match_id, questions=questions)

    @app.post("/api/matches/{match_id}/verify", response_model=VerificationOut)
    def verify_claim(
        match_id: str, body: AnswersIn, user: CurrentUser, tracking_code: TrackingCode = None
    ) -> VerificationOut:
        result = coordinator.verify_claim(match_id, access_of(tracking_code, user), body.cleaned())
        invalidate_caches()
        return VerificationOut(**{f: getattr(result, f) for f in VerificationOut.model_fields})

    @app.post("/api/matches/{match_id}/handover", status_code=204)
    def handover(match_id: str, body: HandoverIn, user: CurrentUser, tracking_code: TrackingCode = None) -> Response:
        coordinator.confirm_handover(match_id, access_of(tracking_code, user), body.pickup_code)
        invalidate_caches()
        return Response(status_code=204)

    # ----------------------------------------------------------- admin APIs
    def require_admin(user: User | None) -> tuple[User, Member | None]:
        if user is None:
            raise HTTPException(401, "Sign in first.")
        member = colleges.membership(user)
        if not colleges.is_super(user) and not (member and member.role is Role.ADMIN):
            raise HTTPException(403, "Admins only.")
        return user, member

    @app.get("/api/admin/colleges", response_model=list[CollegeView])
    def admin_colleges(user: CurrentUser) -> list[CollegeView]:
        user, member = require_admin(user)
        return [view_of(c) for c in coordinator.repo.list_colleges() if colleges.can_view(user, member, c.id)]

    @app.post("/api/admin/colleges", response_model=CollegeCreated, status_code=201)
    def create_college(body: CollegeIn, user: CurrentUser) -> CollegeCreated:
        user, _ = require_admin(user)
        if not colleges.is_super(user):
            raise HTTPException(403, "Only super admins can create colleges.")
        college, admin_code = colleges.create(body.name, body.code)
        return CollegeCreated(college=view_of(college), admin_code=admin_code)

    @app.get("/api/admin/reports", response_model=list[AdminReport])
    def admin_reports(
        user: CurrentUser,
        college_id: Annotated[str, Query(max_length=40)] = "",
        kind: ReportKind | None = None,
        status: ReportStatus | None = None,
        q: Annotated[str, Query(max_length=60)] = "",
    ) -> list[AdminReport]:
        user, member = require_admin(user)
        if not colleges.is_super(user):
            college_id = member.college_id  # college admins only ever see their own college
        if college_id and not colleges.can_view(user, member, college_id):
            raise HTTPException(403, "You can't view that college.")
        names = {c.id: c.name for c in coordinator.repo.list_colleges()}
        needle = q.strip().lower()
        rows = []
        for report in coordinator.repo.all_reports(college_id or None):
            if kind and report.kind is not kind:
                continue
            if status and report.status is not status:
                continue
            text = f"{report.attributes.title} {report.description} {report.contact_name} {report.owner_email}"
            if needle and needle not in text.lower():
                continue
            rows.append(
                AdminReport(
                    report=ReportPublic.of(report),
                    college=names.get(college_of(report.college_id), "Unknown"),
                    reported_by=report.contact_name,
                    email=report.owner_email,
                    matches=len(coordinator.repo.matches_for(report.id)),
                )
            )
        return rows

    # ---------------------------------------------------------- web client
    @app.get("/privacy", include_in_schema=False)
    def privacy() -> FileResponse:
        return FileResponse(STATIC_DIR / "privacy.html", headers={"Cache-Control": "public, max-age=3600"})

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
