def kalman_1d(vals: list[float]) -> list[float]:
    x = vals[0]
    p, q, r = 1.0, 0.03, 0.12
    out = [x]
    for z in vals[1:]:
        p += q
        k = p / (p + r)
        x += k * (z - x)
        p *= 1.0 - k
        out.append(x)
    return out


def analyze_pair(payload: tuple) -> tuple:
    pa, points, b5, s5, roundtrip_fee = payload
    n = len(points)
    if n < 3:
        return pa, 0.0, 0.0, 50.0, 0.0, 0.0

    t0 = points[0][0]
    xs = [pt[0] - t0 for pt in points]
    raw_ys = [pt[1] for pt in points]
    y_base = raw_ys[0]
    if y_base <= 0:
        return pa, 0.0, 0.0, 50.0, 0.0, 0.0

    yn_raw = [((y - y_base) / y_base) * 100.0 for y in raw_ys]
    yn = kalman_1d(yn_raw)

    mean_x = sum(xs) / n
    mean_y = sum(yn) / n
    ss_xx = sum((x - mean_x) ** 2 for x in xs)
    ss_xy = sum((xs[i] - mean_x) * (yn[i] - mean_y) for i in range(n))
    slope = (ss_xy / ss_xx) if ss_xx > 1e-9 else 0.0

    mid = max(1, n // 2)
    v1 = (yn[mid] - yn[0]) / max(0.5, xs[mid] - xs[0])
    v2 = (yn[-1] - yn[mid]) / max(0.5, xs[-1] - xs[mid])
    accel = v2 - v1

    gains, losses = 0.0, 0.0
    for i in range(1, n):
        diff = yn_raw[i] - yn_raw[i - 1]
        if diff > 0:
            gains += diff
        else:
            losses -= diff

    if gains + losses == 0:
        rsi = 50.0
    elif losses == 0:
        rsi = 95.0
    else:
        rsi = 100.0 - (100.0 / (1.0 + (gains / losses)))

    ofi = (b5 - s5) / max(1, b5 + s5)
    jump = yn_raw[-1]

    projected_move = (slope * 95.0) + (jump * 1.55) + (ofi * 0.80)
    net_edge = projected_move - roundtrip_fee
    return pa, jump, accel, rsi, ofi, net_edge
