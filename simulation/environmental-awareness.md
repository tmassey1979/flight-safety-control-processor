# Environmental-awareness simulation

## Purpose

This milestone adds an offline model for evaluating the separation risk of
already-detected objects. It extends the existing sensor-ingress and data-quality
architecture without changing the command governor or output-authority boundary.

## Model inputs

Each abstract observation carries a track identifier, source identifier, object
category, timestamp, relative 2D position and velocity, confidence, and a
conservative uncertainty radius. Categories are limited to aircraft,
uncrewed aircraft, physical obstacle, and unknown object. Unknown objects are
not assumed safe; they receive the same geometric assessment as identified
objects.

## Model outputs

The evaluator returns one of four labels:

- clear: modeled closest approach is outside the caution band.
- caution: modeled closest approach is near the configured protected radius.
- hazard: uncertainty-adjusted closest approach is within the protected radius.
- unavailable: the observation is invalid, stale, future-dated, or below the
  confidence floor. Unavailable is never silently converted to clear.

The closest-point-of-approach calculation is a simple constant-relative-velocity
mathematical fixture. The policy values are synthetic test parameters, not
aircraft separation standards, sensor performance claims, or validated thresholds.

## Explicit boundaries

- No radar waveform processing, antenna design, target recognition, or sensor driver.
- No identification or classification of weapons or munitions.
- No interception, engagement, targeting, or countermeasure behavior.
- No route selection, evasive maneuver generation, flight-control law, or actuator command.
- No real-time, hardware-in-the-loop, flight, or certification evidence.

The model is an architecture and software-verification experiment only. A real
system would require qualified aerospace engineering, aircraft-level hazard
analysis, sensor validation, assurance evidence, and independent review.
