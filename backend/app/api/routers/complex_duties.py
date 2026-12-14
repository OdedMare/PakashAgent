"""`/api/complex/duty*` -- the מכלול's duties (תורנויות).

The commander's routes take the מכלול from `pakash_commander`, never from
the request; a duty type, a duty or a team of another מכלול is a 404.
`/api/complex/team-duties` is the one read a team's own commander (or the
מכלול commander inside it) has: their soldiers' duties, read only.
"""

from fastapi import APIRouter, Depends

from app.api.contracts import (
    DutyApproveRequest, DutyAssignRequest, DutyTypePatch, DutyTypeRequest,
    RequestDecision,
)


class ComplexDutyRoutes:
    def __init__(self, service, guards):
        self._service = service
        self._guards = guards

    def register(self, router: APIRouter) -> None:
        self._register_types(router)
        self._register_duties(router)

        service, boss = self._service, self._guards.boss()

        @router.get("/team-duties")
        def team_duties(start: str, end: str, session: dict = Depends(boss)) -> list:
            return service.team_duties(session["team_id"], start, end)

        self._register_approvals(router)

    def _register_approvals(self, router: APIRouter) -> None:
        """An organic team's own commander ruling on duties asked of their
        soldiers (D57). `own_manager`: the מכלול commander asked, and cannot
        also answer."""
        service, own_manager = self._service, self._guards.own_manager()

        @router.get("/duty-requests")
        def waiting(session: dict = Depends(own_manager)) -> list:
            return service.waiting(session["team_id"])

        @router.post("/duty-requests/{duty_id}/approve")
        def approve(duty_id: str, session: dict = Depends(own_manager)) -> dict:
            return service.approve_request(session["team_id"], duty_id)

        @router.post("/duty-requests/{duty_id}/reject")
        def reject(
            duty_id: str, request: RequestDecision, session: dict = Depends(own_manager),
        ) -> dict:
            return service.reject_request(session["team_id"], duty_id, request.reason)

    def _register_types(self, router: APIRouter) -> None:
        service, commander = self._service, self._guards.commander()

        @router.get("/duty-types")
        def types(session: dict = Depends(commander)) -> list:
            return service.types(session["complex_id"])

        @router.post("/duty-types")
        def create_type(
            request: DutyTypeRequest, session: dict = Depends(commander),
        ) -> dict:
            return service.create_type(session["complex_id"], request.model_dump())

        @router.patch("/duty-types/{type_id}")
        def update_type(
            type_id: str, request: DutyTypePatch,
            session: dict = Depends(commander),
        ) -> dict:
            return service.update_type(
                session["complex_id"], type_id,
                request.model_dump(exclude_unset=True),
            )

        @router.delete("/duty-types/{type_id}")
        def delete_type(type_id: str, session: dict = Depends(commander)) -> dict:
            service.delete_type(session["complex_id"], type_id)
            return {"status": "ok"}

    def _register_duties(self, router: APIRouter) -> None:
        service, commander = self._service, self._guards.commander()

        @router.get("/duty-roster")
        def roster(session: dict = Depends(commander)) -> list:
            """Every soldier of the מכלול's משמרות, for the picker."""
            return service.roster(session["complex_id"])

        @router.get("/duties")
        def duties(start: str, end: str, session: dict = Depends(commander)) -> dict:
            return service.duties(session["complex_id"], start, end)

        @router.post("/duties")
        def assign(
            request: DutyAssignRequest, session: dict = Depends(commander),
        ) -> dict:
            """Seats one soldier for one whole day. `conflicts` lists the
            shifts it now blocks -- a warning, and still a 200."""
            return service.assign(
                session["complex_id"], request.duty_type_id, request.team_id,
                request.employee, request.duty_date, request.note,
                blocks=request.blocks,
            )

        @router.post("/duties/suggest")
        def suggest(start: str, end: str, session: dict = Depends(commander)) -> dict:
            """"מלא בהוגנות": a pick for every open seat, with its reason.
            Writes nothing; `duties/approve` seats what the commander kept."""
            return service.suggest(session["complex_id"], start, end)

        @router.post("/duties/approve")
        def approve(request: DutyApproveRequest, session: dict = Depends(commander)) -> dict:
            return service.approve(
                session["complex_id"], [row.model_dump() for row in request.rows])

        @router.get("/duties/balance")
        def balance(start: str, end: str, session: dict = Depends(commander)) -> dict:
            return service.balance(session["complex_id"], start, end)

        @router.delete("/duties/{duty_id}")
        def cancel(duty_id: str, session: dict = Depends(commander)) -> dict:
            return service.cancel(session["complex_id"], duty_id)
