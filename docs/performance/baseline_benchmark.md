# Performance Benchmark - Corrected Cold vs Cached

**Date:** 2026-03-24
**Environment:** Docker + PostgreSQL 16 + Public ORS API
**Branch:** `feature/geometry-simplification-100m`
**Optimizations:** Redis Caching + Tuples + RDP Geometry Simplification (100m)

---

## 📊 Results Summary

This benchmark uses the project management commands and reflects a corrected methodology for true cold execution.

### 1) True Cold Baseline (`benchmark_baseline`)

| Route | Avg (ms) | Min (ms) | Max (ms) |
|-------|----------|----------|----------|
| **LA -> Las Vegas (~270mi)** | **1801.1** | 1663.8 | 2052.7 |
| **NY -> Miami (~1280mi)** | **2278.7** | 2043.3 | 2475.4 |
| **Chicago -> Houston (~1080mi)** | **2158.8** | 2021.7 | 2350.4 |
| **Overall** | **2079.5** | - | - |

### 2) Cached Benchmark (`benchmark_cached`)

| Scenario | Avg (ms) |
|----------|----------|
| **Cache MISS** | **1720.2** |
| **Cache HIT** | **20.7** |

**Cache improvement:** ~**98.8%** (MISS -> HIT)

---

## 🔍 Important Methodology Note

Previous baseline records mixed cold and hot values because cache was not cleared before every iteration.

The benchmark command was updated to enforce a true cold path:
- `cache.clear()` after warmup
- `cache.clear()` before each iteration in `benchmark_baseline`

This prevents accidental ~15-30ms cache hits from contaminating cold metrics.

---

## 📦 Geometry Payload Reduction (RDP)

For NY -> LA (longest common demo route):
- Pretty JSON lines: **86,682 -> 7,271**
- Reduction: **~91.6%**

User-reported cached latency in Postman:
- **~116ms -> ~16ms** on NY -> LA

---

## ⚠️ Experiment: Async/Parallel Execution (Negative Result)

We implemented a `ThreadPoolExecutor` (max_workers=3) to attempt parallelizing the requests.
**Result:** Performance **degraded** by ~77%.

| Metric | Synchronous (Hot Cache) | Async (Hot Cache) | Difference |
|--------|-------------------------|-------------------|------------|
| **Avg Latency** | ~46.2 ms | ~81.8 ms | **+77% (Slower)** |

**Analysis:**
For low concurrency (1-3 requests), the overhead of Python's `threading` (context switching + GIL contention during JSON serialization) outweighs the I/O benefits, especially when Redis makes the "I/O" part negligible (~1ms).

**Code Snippet Attempted:**
```python
# The Async logic that was tested and discarded due to overhead:
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
    futures = [executor.submit(make_request, item) for item in work_items]
    for future in concurrent.futures.as_completed(futures):
        # ... processing results
```

**Conclusion:** We will stick to the **Synchronous** implementation for the baseline script as it provides a more accurate representation of individual request latency.

---

## ✅ Recommendation
- Keep Redis caching as primary latency optimization.
- Keep tuple geometry representation.
- Keep RDP simplification at 100m by default and tune via env var when needed.
