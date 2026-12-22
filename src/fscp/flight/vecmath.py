"""Minimal 3-vector and quaternion helpers (stdlib only, deterministic)."""
from __future__ import annotations

import math
from typing import Sequence

Vec = tuple[float, float, float]
Quat = tuple[float, float, float, float]  # (w, x, y, z), body -> world


def add(a: Vec, b: Vec) -> Vec:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a: Vec, b: Vec) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def scale(a: Vec, k: float) -> Vec:
    return (a[0] * k, a[1] * k, a[2] * k)


def dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Vec, b: Vec) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a: Vec) -> float:
    return math.sqrt(dot(a, a))


def normalize(a: Vec) -> Vec:
    n = norm(a)
    return a if n == 0.0 else scale(a, 1.0 / n)


def clip(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


def clip_norm(a: Vec, limit: float) -> Vec:
    n = norm(a)
    return a if n <= limit or n == 0.0 else scale(a, limit / n)


def q_mul(a: Quat, b: Quat) -> Quat:
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    )


def q_conj(q: Quat) -> Quat:
    return (q[0], -q[1], -q[2], -q[3])


def q_normalize(q: Quat) -> Quat:
    n = math.sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3])
    return (1.0, 0.0, 0.0, 0.0) if n == 0.0 else (q[0] / n, q[1] / n, q[2] / n, q[3] / n)


def q_rotate(q: Quat, v: Vec) -> Vec:
    """Rotate body vector v into the world frame."""
    w, x, y, z = q
    t = cross((x, y, z), v)
    t = scale(t, 2.0)
    return add(add(v, scale(t, w)), cross((x, y, z), t))


def q_rotate_inv(q: Quat, v: Vec) -> Vec:
    """Rotate world vector v into the body frame."""
    return q_rotate(q_conj(q), v)


def q_integrate(q: Quat, omega_body: Vec, dt: float) -> Quat:
    half = 0.5 * dt
    dq = (0.0, omega_body[0] * half, omega_body[1] * half, omega_body[2] * half)
    qd = q_mul(q, dq)
    return q_normalize((q[0] + qd[0], q[1] + qd[1], q[2] + qd[2], q[3] + qd[3]))


def q_from_euler(roll: float, pitch: float, yaw: float) -> Quat:
    cr, sr = math.cos(roll / 2), math.sin(roll / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    return (
        cr * cp * cy + sr * sp * sy,
        sr * cp * cy - cr * sp * sy,
        cr * sp * cy + sr * cp * sy,
        cr * cp * sy - sr * sp * cy,
    )


def q_to_euler(q: Quat) -> Vec:
    w, x, y, z = q
    roll = math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
    pitch = math.asin(clip(2 * (w * y - z * x), -1.0, 1.0))
    yaw = math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    return (roll, pitch, yaw)


def q_from_two_vectors(a: Vec, b: Vec) -> Quat:
    """Shortest rotation taking unit vector a onto unit vector b."""
    c = cross(a, b)
    d = dot(a, b)
    if d < -0.999999:
        axis = normalize(cross(a, (1.0, 0.0, 0.0)) if abs(a[0]) < 0.9 else cross(a, (0.0, 1.0, 0.0)))
        return (0.0, axis[0], axis[1], axis[2])
    return q_normalize((1.0 + d, c[0], c[1], c[2]))


def solve_linear(a: Sequence[Sequence[float]], b: Sequence[float]) -> list[float]:
    """Gauss-Jordan solve of a small dense system; raises ValueError if singular."""
    n = len(b)
    m = [list(map(float, row)) + [float(b[i])] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            raise ValueError("singular matrix")
        m[col], m[piv] = m[piv], m[col]
        p = m[col][col]
        m[col] = [v / p for v in m[col]]
        for r in range(n):
            if r != col and m[r][col] != 0.0:
                f = m[r][col]
                m[r] = [rv - f * cv for rv, cv in zip(m[r], m[col])]
    return [m[i][n] for i in range(n)]
