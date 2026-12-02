"""Research routing based only on previously observed costs and current admission state."""
from collections import defaultdict
from statistics import median


def split(tickets, width):
    return [tickets[i::width] for i in range(width)]


def bucket(meshes, ticket):
    from human_eye_plugin.surface_proximity import _use_032_surface

    _, left_id, right_id = ticket
    left, right = meshes[left_id], meshes[right_id]
    route = '032' if _use_032_surface(left, right) else 'r3'
    product = len(left.faces) * len(right.faces)
    return f'{route}/{(product.bit_length() - 1) // 2}'


def calibrate(measurements, cells, starts):
    grouped = defaultdict(list)
    for shape, elapsed in measurements:
        grouped[shape].append(elapsed)
    costs = {shape: median(values) / 1e6 for shape, values in grouped.items()}
    scale = defaultdict(list)
    overhead = defaultdict(list)
    memory = defaultdict(list)
    for row in cells:
        width = row['width']
        lanes = split([costs[shape] for shape in row['buckets']], width)
        predicted = max(map(sum, lanes))
        observed = max(lane['end_ns'] - lane['start_ns'] for lane in row['lanes']) / 1e6
        scale[width].append(observed / predicted)
        overhead[width].append(max(0, row['ns'] / 1e6 - observed))
        memory[width].append(sum(lane.get('working_set', 0) or 0 for lane in row['lanes']))
    return dict(
        bucket_ms=costs,
        observations={shape: len(times) for shape, times in grouped.items()},
        factor={str(width): median(values) for width, values in scale.items()},
        overhead_ms={str(width): median(values) for width, values in overhead.items()},
        lifecycle_ms={str(width): median(values) / 1e6 for width, values in starts.items()},
        worker_bytes={str(width): max(values) for width, values in memory.items()},
    )


def decide(weights, model, *, ready, capacity, free_bytes, remaining_ms, independent, compute=True):
    if not independent:
        return 1, 'ordered_live_admission', {}
    if not compute or len(weights) < 2:
        return 1, 'cache_or_single_job', {}
    if not all(weight is not None and weight > 0 for weight in weights):
        return 1, 'uncalibrated_shape', {}

    estimates = {}
    for width in (1, 2, 4):
        key = str(width)
        if key not in model['factor'] or width > min(capacity, len(weights)):
            continue
        if width > 1 and model['worker_bytes'][key] > free_bytes:
            continue
        lanes = split(weights, width)
        elapsed_ms = model['overhead_ms'][key] + max(map(sum, lanes)) * model['factor'][key]
        if width > 1 and not ready:
            elapsed_ms += model['lifecycle_ms'][key]
        estimates[width] = elapsed_ms

    if 1 not in estimates:
        return 1, 'capacity', estimates
    affordable = [width for width, cost in estimates.items() if cost * 1.2 < remaining_ms]
    if not affordable:
        return 1, 'deadline', estimates
    best = min(affordable, key=estimates.get)
    gain = estimates[1] - estimates[best]
    if best == 1 or gain < max(5, 0.10 * estimates[1]):
        return 1, 'insufficient_net_gain', estimates
    return best, 'estimated_net_gain', estimates
