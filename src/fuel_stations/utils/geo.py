"""Geospatial utility functions for distance calculations and spatial queries."""

from math import atan2, cos, radians, sin, sqrt


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great-circle distance between two points on Earth using Haversine formula.

    Args:
        lat1: Latitude of first point in decimal degrees
        lon1: Longitude of first point in decimal degrees
        lat2: Latitude of second point in decimal degrees
        lon2: Longitude of second point in decimal degrees

    Returns:
        Distance in miles

    Accuracy:
        <0.5% error for distances <1000 miles
        Assumes spherical Earth (actual error ~2 miles for 500-mile queries)

    Example:
        >>> haversine(34.05, -118.25, 40.71, -74.01)  # LA to NYC
        2451.2
    """
    R = 3959  # Earth radius in miles

    # Convert to radians
    lat1_rad, lon1_rad = radians(lat1), radians(lon1)
    lat2_rad, lon2_rad = radians(lat2), radians(lon2)

    # Differences
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad

    # Haversine formula
    a = sin(dlat / 2) ** 2 + cos(lat1_rad) * cos(lat2_rad) * sin(dlon / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))

    return R * c


def get_bounding_box(lat: float, lon: float, radius_miles: float) -> dict[str, float]:
    """
    Calculate bounding box (lat/lon bounds) for a square around a point.

    This is a FAST approximation for pre-filtering database queries.
    The box is slightly oversized, which is acceptable since we refine with Haversine.

    Args:
        lat: Center latitude in decimal degrees
        lon: Center longitude in decimal degrees
        radius_miles: Radius in miles

    Returns:
        Dictionary with keys: lat_min, lat_max, lon_min, lon_max

    Performance:
        This reduces candidate stations from 8153 to ~50 for a 500-mile radius,
        enabling fast Haversine refinement.

    Example:
        >>> bbox = get_bounding_box(40.71, -74.01, 500)  # NYC, 500mi radius
        >>> bbox['lat_min'], bbox['lat_max']
        (33.46, 47.96)
    """
    # 1 degree of latitude ≈ 69 miles (constant everywhere on Earth)
    lat_delta = radius_miles / 69.0

    # 1 degree of longitude varies by latitude (narrower near poles)
    # At equator: 69 miles, at 40°N: ~53 miles
    lon_delta = radius_miles / (69.0 * cos(radians(lat)))

    return {
        "lat_min": lat - lat_delta,
        "lat_max": lat + lat_delta,
        "lon_min": lon - lon_delta,
        "lon_max": lon + lon_delta,
    }


def _point_to_segment_distance_miles(
    point: tuple[float, float],
    seg_start: tuple[float, float],
    seg_end: tuple[float, float],
) -> float:
    """Return shortest distance in miles from a point to a segment."""
    px, py = point[1], point[0]  # lon, lat
    ax, ay = seg_start[1], seg_start[0]
    bx, by = seg_end[1], seg_end[0]

    avg_lat_rad = radians((seg_start[0] + seg_end[0] + point[0]) / 3.0)
    miles_per_deg_lat = 69.0
    miles_per_deg_lon = 69.0 * cos(avg_lat_rad)

    pxm, pym = px * miles_per_deg_lon, py * miles_per_deg_lat
    axm, aym = ax * miles_per_deg_lon, ay * miles_per_deg_lat
    bxm, bym = bx * miles_per_deg_lon, by * miles_per_deg_lat

    abx = bxm - axm
    aby = bym - aym
    apx = pxm - axm
    apy = pym - aym

    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq == 0:
        dx = pxm - axm
        dy = pym - aym
        return sqrt(dx * dx + dy * dy)

    t = max(0.0, min(1.0, (apx * abx + apy * aby) / ab_len_sq))
    proj_x = axm + t * abx
    proj_y = aym + t * aby

    dx = pxm - proj_x
    dy = pym - proj_y
    return sqrt(dx * dx + dy * dy)


def simplify_geometry(
    geometry: list[tuple[float, float]], tolerance_miles: float
) -> list[tuple[float, float]]:
    """Simplify route geometry using Ramer-Douglas-Peucker."""
    if len(geometry) <= 2 or tolerance_miles <= 0:
        return geometry

    keep = [False] * len(geometry)
    keep[0] = True
    keep[-1] = True

    stack: list[tuple[int, int]] = [(0, len(geometry) - 1)]

    while stack:
        start_idx, end_idx = stack.pop()
        if end_idx - start_idx <= 1:
            continue

        max_distance = -1.0
        farthest_idx = -1
        for idx in range(start_idx + 1, end_idx):
            distance = _point_to_segment_distance_miles(
                geometry[idx],
                geometry[start_idx],
                geometry[end_idx],
            )
            if distance > max_distance:
                max_distance = distance
                farthest_idx = idx

        if max_distance > tolerance_miles and farthest_idx != -1:
            keep[farthest_idx] = True
            stack.append((start_idx, farthest_idx))
            stack.append((farthest_idx, end_idx))

    return [point for idx, point in enumerate(geometry) if keep[idx]]
