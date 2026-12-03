"""Pruebas de HandleVehicleStatusChangedEventUseCase."""

from __future__ import annotations

from assignments.application.use_cases.handle_vehicle_status_event import (
    HandleVehicleStatusChangedEventUseCase,
    VehicleStatusChangedEvent,
)
from tests.unit.application.fakes import FakeVehicleBlockRepository


def test_blocks_the_vehicle_when_it_is_not_assignable() -> None:
    repository = FakeVehicleBlockRepository()
    use_case = HandleVehicleStatusChangedEventUseCase(repository)

    use_case.execute(VehicleStatusChangedEvent(vehicle_id="veh-1", is_assignable=False))

    assert repository.blocked_ids() == {"veh-1"}


def test_unblocks_the_vehicle_when_it_becomes_assignable_again() -> None:
    repository = FakeVehicleBlockRepository({"veh-1"})
    use_case = HandleVehicleStatusChangedEventUseCase(repository)

    use_case.execute(VehicleStatusChangedEvent(vehicle_id="veh-1", is_assignable=True))

    assert repository.blocked_ids() == set()
