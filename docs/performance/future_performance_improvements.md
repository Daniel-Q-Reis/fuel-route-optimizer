# Future Performance Improvements Playbook

**Date:** 2026-03-24  
**Scope:** Candidate optimizations not yet implemented  
**Audience:** Future maintainers and performance-focused contributors

---

## Why this document exists

The project already improved a lot with:
- Redis caching
- geometry tuple representation
- RDP geometry simplification (100m)
- corrected cold benchmark methodology

This document captures the next set of high-impact options, with implementation ideas, trade-offs, and expected gains.

> Note: gains are directional estimates based on current behavior (public ORS, intercontinental latency, route payload profile).

---

## Current bottlenecks (observed)

1. **Cold path is dominated by external ORS + network latency.**
2. **Hot path can still pay payload serialization/transfer costs for very long routes.**
3. **Geometry-heavy responses do more work than many clients actually need.**

---

## Quick prioritization (recommended order)

1. **Encoded polyline output option** (very high impact, low-medium effort)
2. **Selective geometry output modes** (`full`, `compact`, `minimal`, `none`)
3. **Angle-based collinearity pre-pass + RDP** (payload/CPU optimization)
4. **Coordinate precision reduction** (cheap size win)
5. **HTTP compression hardening (gzip/brotli)**
6. **Route-corridor/sampled station search** (algorithmic improvement)
7. **Regional/self-hosted ORS** (largest cold-latency win, infra effort)

---

## 1) Angle-based collinearity filtering ("ignore almost-straight lines")

### What
Remove middle point `B` from `A-B-C` if direction change is very small (for example `< 1 to 2` degrees), then run RDP.

### Why
RDP alone is already strong, but an angle pre-pass can remove obvious near-collinear points earlier and faster.

### Example implementation (concept)

```python
def bearing_deg(a, b):
    # returns initial bearing in degrees [0, 360)
    ...

def angle_delta(d1, d2):
    raw = abs(d1 - d2) % 360
    return min(raw, 360 - raw)

def filter_collinear(points, max_turn_deg=2.0, max_segment_m=300):
    if len(points) <= 2:
        return points

    kept = [points[0]]
    for i in range(1, len(points) - 1):
        a, b, c = points[i - 1], points[i], points[i + 1]
        turn = angle_delta(bearing_deg(a, b), bearing_deg(b, c))
        if turn >= max_turn_deg:
            kept.append(b)
            continue

        # guard: keep more points if spacing gets too large
        if distance_meters(kept[-1], c) > max_segment_m:
            kept.append(b)

    kept.append(points[-1])
    return kept
```

### Drawbacks
- If threshold is too aggressive, curved roads may look over-simplified.
- Must keep endpoint and max-spacing guards for map visual quality.

### Expected gain
- **Payload size:** additional **10-30%** reduction on top of current RDP in straight-heavy routes.
- **Hot latency:** often **5-20ms** better on large payload routes.
- **Cold latency:** low-to-moderate impact (network/ORS still dominant).

---

## 2) Encoded polyline response mode

### What
Return route geometry as Google/ORS-style encoded polyline string instead of list of points.

### Why
Huge compression compared to JSON arrays of coordinates.

### Example API shape

```json
{
  "route": {
    "distance_miles": 2789.1,
    "duration_hours": 41.2,
    "geometry_encoding": "polyline6",
    "geometry": "}mqiFf`ejV..."
  }
}
```

### Drawbacks
- Clients need decoder support.
- Slight CPU cost to encode/decode.
- Requires API versioning or optional parameter for backward compatibility.

### Expected gain
- **Payload size:** **40-80%** smaller versus point arrays.
- **Hot latency:** commonly **10-50ms** better for long routes.
- **Bandwidth cost:** meaningful reduction.

---

## 3) Geometry response levels (client-driven)

### What
Add request parameter to control geometry detail:
- `full`: current full detail (post-simplification)
- `compact`: stronger simplification
- `minimal`: only key anchors/turns
- `none`: no geometry in response

### Example

```http
POST /api/v1/optimize-route/?geometry_level=none
```

### Drawbacks
- More API behavior variants to test/document.
- Caching keys must include `geometry_level`.

### Expected gain
- **Payload size:** up to **~95-99%** for `none`.
- **Hot latency:** often **10-100ms** depending on route size and client location.

---

## 4) Coordinate precision reduction

### What
Round response coordinates to fewer decimals (for example 6 -> 5 or 4).

### Why
Less JSON text, less serialization overhead.

### Example

```python
lat = round(lat, 5)
lon = round(lon, 5)
```

### Drawbacks
- Small loss of geometric precision.
- Must align with frontend rendering needs.

### Expected gain
- **Payload size:** **5-20%** reduction.
- **Hot latency:** small, usually **1-10ms** improvement on long routes.

---

## 5) Enforce HTTP compression (gzip/brotli)

### What
Guarantee compression in reverse proxy/app server for JSON responses.

### Why
Even with simplification, large JSON compresses very well.

### Drawbacks
- Extra CPU for compression.
- Need sensible thresholds and compression levels.

### Expected gain
- **Transferred bytes:** often **60-90%** less for JSON.
- **User-perceived latency:** moderate-to-high improvement on slower links.

---

## 6) Algorithmic station search reduction (sampling/corridor)

### What
Reduce how often nearby-station search runs over geometry:
- sample checkpoints every `X` miles (for example 5-10 mi), or
- build route corridor windows and query candidates per window.

### Why
Current approach can still iterate many geometry points for long routes.

### Example idea

```python
checkpoints = sample_geometry_by_distance(geometry, every_miles=7.5)
for cp in checkpoints:
    candidates = query_candidates(cp, radius_miles=effective_range)
    ...
```

### Drawbacks
- More complex correctness guarantees.
- Must verify no missed stations in sparse regions.

### Expected gain
- **CPU/query workload:** **20-60%** reduction in route optimization phase.
- **Cold latency:** moderate gains when Django-side processing is significant.

---

## 7) Multi-layer caching strategy

### What
Add L1 in-process cache (very short TTL) over Redis L2 for hottest keys.

### Why
Avoid Redis round trip for repeated bursts on same process.

### Drawbacks
- Per-process cache incoherence.
- Memory footprint and invalidation complexity.

### Expected gain
- **Hot latency:** usually small but measurable (**1-5ms**).
- Better p95 under burst traffic.

---

## 8) Stale-while-revalidate for route cache

### What
Serve slightly stale cache immediately, refresh asynchronously in background.

### Why
Keeps latency low even when key expires.

### Drawbacks
- Slightly stale data window.
- Background job complexity.

### Expected gain
- Smoother p95/p99 latency, fewer cold spikes.

---

## 9) ORS locality improvement (regional or self-hosted)

### What
Use ORS endpoint closer to app/users, or self-host ORS in-region.

### Why
Cold path is currently dominated by external network + remote ORS processing.

### Drawbacks
- Infrastructure cost and operational ownership.
- Upgrade/monitoring burden.

### Expected gain
- **Cold latency:** potentially the **largest absolute win** (hundreds of ms).
- Better consistency and SLA control.

---

## 10) Benchmark quality improvements

### What
Make benchmark outputs harder to misread:
- report p50/p90/p95/p99
- separate cold and hot by design
- include payload size and geometry point count in benchmark output

### Why
Prevents cache contamination and makes optimization impact obvious.

### Drawbacks
- Slightly more benchmark code and reporting complexity.

### Expected gain
- Better decision quality; less risk of false conclusions.

---

## Suggested implementation roadmap

### Phase A (high impact, low risk)
1. Add `geometry_level` parameter (`full|compact|minimal|none`)
2. Add encoded polyline optional output
3. Add benchmark metrics for payload bytes/line count/points

### Phase B (geometry pipeline tuning)
4. Add angle pre-pass before RDP with strong safety guards
5. Add adaptive tolerance by route length (for `compact` mode)
6. Add coordinate precision policy by mode

### Phase C (algorithm + infra)
7. Add sampled/corridor station search strategy behind feature flag
8. Evaluate regional/self-hosted ORS and compare p95 cold latency

---

## Safety and compatibility checklist

- Keep current response as default for backward compatibility.
- Gate new behavior via explicit query parameter or API version.
- Include geometry mode and algorithm version in cache keys.
- Add golden-route tests for shape fidelity and stop correctness.
- Track p95 and payload in CI benchmark snapshots.

---

## Final recommendation

If only one thing is implemented next, choose:
**Encoded polyline + geometry levels**.

It gives the best immediate product impact (payload + speed) with low algorithmic risk.
