"""HTTP API routers. `app.main.create_app` mounts them in this order."""

from app.api import account, admin, public, reports, web

ROUTERS = (public.router, account.router, reports.router, admin.router, web.router)

__all__ = ["ROUTERS"]
