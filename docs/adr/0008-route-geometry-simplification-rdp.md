# ADR 0008: Route Geometry Simplification with Ramer-Douglas-Peucker

**Status:** Accepted
**Date:** 2026-03-24
**Decision Makers:** Backend Team

## Context

For long-distance routes (for example NY -> LA), the API returned very dense route geometry from OpenRouteService.

Observed effect in production-like tests:
- Response payload reached ~86,682 pretty-printed JSON lines on NY -> LA.
- Cached requests still paid extra serialization/transfer cost due to payload size.
- The route optimization logic does not require sub-meter precision for every intermediate point.

The project goal remains: return results as quickly as possible while preserving route fidelity.

## Decision

Apply **Ramer-Douglas-Peucker (RDP)** simplification to ORS route geometry before returning API responses.

Implementation details:
- Geometry is converted to tuples `(lat, lon)`.
- Simplification runs in `ORSClient.get_directions()`.
- Default tolerance: `100m`.
- Configurable via `GEOMETRY_SIMPLIFICATION_TOLERANCE_METERS`.

Files:
- `src/fuel_stations/utils/geo.py` (`simplify_geometry` + point-to-segment distance)
- `src/fuel_stations/clients/openrouteservice.py` (integration)
- `src/fuel-route-optimizer/settings/base.py` (new setting)
- `.env.example` (documentation)

## Why RDP

RDP preserves critical shape points (turns and endpoints) while removing near-collinear points.

Compared with fixed-point sampling (for example "keep one point each X meters"):
- Better geometric fidelity at turns.
- Better compression on straight segments.
- Deterministic and lightweight for API workloads.

## Performance Evidence

### Payload reduction (NY -> LA)
- Before: ~86,682 lines
- After: ~7,271 lines
- Reduction: ~91.6%

### Benchmark evidence (local Docker, public ORS)

`benchmark_cached`:
- Cache MISS: `1720.2ms`
- Cache HIT: `20.7ms`
- Improvement: `98.8%`

### User-reported Postman evidence (same optimization branch)
- NY -> LA cached request: ~`116ms` -> ~`16ms`

## Consequences

### Positive
- Much smaller response bodies for long routes.
- Faster cached responses due to lower serialization and transfer overhead.
- Less memory pressure in Python and clients processing the response.

### Trade-offs
- Geometry is simplified; tiny local route details may be removed.
- Tolerance tuning is environment-dependent (higher tolerance = smaller payload, lower fidelity).

## Rollout and Safety

- Default tolerance is conservative (`100m`).
- Setting is environment-controlled for fast rollback/tuning.
- Unit tests verify endpoint preservation and significant-turn retention.

## Reproduction

```bash
docker-compose exec redis redis-cli -n 1 FLUSHDB
docker-compose exec web python manage.py benchmark_baseline

docker-compose exec redis redis-cli -n 1 FLUSHDB
docker-compose exec web python manage.py benchmark_cached
```
