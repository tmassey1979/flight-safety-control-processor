"""Closed-loop simulation harness: vehicle + sensors + PL flight-controller reference."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .manager import FlightManager, ManagerStatus
from .vehicle import Sensors, Vehicle, VehicleState


@dataclass
class Sample:
    t: float
    p: tuple
    v: tuple
    q: tuple
    mode: str
    obstacle_limited: bool
    min_obstacle: float | None


@dataclass
class SimResult:
    samples: list[Sample] = field(default_factory=list)
    status: ManagerStatus | None = None


def run(manager: FlightManager, vehicle: Vehicle, sensors: Sensors, duration: float,
        dt: float = 0.002, on_step: Callable[[float, FlightManager, Vehicle, Sensors], None] | None = None,
        log_every: int = 10) -> SimResult:
    res = SimResult()
    n = int(round(duration / dt))
    for k in range(n):
        t = k * dt
        if on_step:
            on_step(t, manager, vehicle, sensors)
        frame = sensors.read(t, vehicle.s)
        cmds, status = manager.step(frame, dt)
        vehicle.step(cmds, dt)
        res.status = status
        if k % log_every == 0:
            mo = None
            for c in sensors.obstacles:
                import math
                d = math.hypot(c.x - vehicle.s.p[0], c.y - vehicle.s.p[1]) - c.radius
                mo = d if mo is None else min(mo, d)
            res.samples.append(Sample(t, vehicle.s.p, vehicle.s.v, vehicle.s.q, status.mode.value,
                                      bool(status.control and status.control.obstacle_limited), mo))
    return res


def new_flight(params=None, seed: int = 1, failed_motors=frozenset(), **manager_kwargs):
    from .vehicle import VehicleParams
    params = params or VehicleParams()
    vehicle = Vehicle(params, VehicleState(), failed_motors)
    sensors = Sensors(seed=seed)
    manager = FlightManager(params, **manager_kwargs)
    return manager, vehicle, sensors
