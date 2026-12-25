"""S-parameters to the numbers a designer compares."""
import numpy as np


def read(path):
    import skrf

    n = skrf.Network(str(path))
    keep = n.f > 0
    return n.f[keep] / 1e9, n.z[keep], n.y[keep], n.s[keep]


def _at(g, f, x):
    """x at the frequency g, None when the solved points around g are too far apart to read between them."""
    near = int(np.argmin(abs(f - g)))
    if abs(f[near] - g) <= 1e-3 * g:
        return float(x[near])
    k = int(np.searchsorted(f, g))
    if 0 < k < len(f) and f[k] - f[k - 1] <= 0.12 * g:
        return float(np.interp(g, f, x))
    return float(x[near]) if abs(f[near] - g) <= 0.015 * g else None


def _cross(f, x):
    """First frequency where x goes from positive to not positive, None if it does not."""
    k = np.flatnonzero((x[:-1] > 0) & (x[1:] <= 0))
    return float(f[k[0]] + (f[k[0] + 1] - f[k[0]]) * x[k[0]] / (x[k[0]] - x[k[0] + 1])) if len(k) else None


def curves(path, kind, pairs):
    """{name: values over f}. A pair (a, b) is driven between its two ports, every other port is open."""
    f, z, y, s = read(path)
    w, n, out = 2e9 * np.pi * f, z.shape[-1], {}
    if kind == "line":
        i, j = pairs[0]
        s21, s11 = s[:, j - 1, i - 1], s[:, i - 1, i - 1]
        out["S21 dB"], out["S11 dB"] = 20 * np.log10(abs(s21)), 20 * np.log10(abs(s11))
        out["S21 deg"] = np.degrees(np.unwrap(np.angle(s21)))
        return f, out
    if kind == "capacitor":
        i, j = pairs[0] if len(pairs[0]) == 2 else (pairs[0][0], None)  # one port: between its two terminals
        ys = -y[:, i - 1, j - 1] if j else y[:, i - 1, i - 1]
        out["C fF"], out["G uS"], out["Q"] = ys.imag / w * 1e15, ys.real * 1e6, ys.imag / ys.real
        return f, out
    v = np.zeros((len(pairs), n))
    for k, pair in enumerate(pairs):  # (a,) is the port a alone, between its own two terminals
        v[k, pair[0] - 1] = 1
        if len(pair) == 2:
            v[k, pair[1] - 1] = -1
    zz = np.einsum("ai,fij,bj->fab", v, z, v)
    for k in range(len(pairs)):
        t = "" if len(pairs) == 1 else str(k + 1)
        out[f"L{t} pH"], out[f"R{t} ohm"] = zz[:, k, k].imag / w * 1e12, zz[:, k, k].real
        out[f"Q{t}"] = zz[:, k, k].imag / zz[:, k, k].real
    if len(pairs) == 2:
        out["k"] = abs(zz[:, 0, 1].imag) / np.sqrt(abs(zz[:, 0, 0].imag * zz[:, 1, 1].imag))
    out["C fF"] = y.sum(axis=(1, 2)).imag / w * 1e15
    return f, out


def peaks(f, c):
    """Peak of each Q and the frequency where it crosses zero, both read between the solved points."""
    out = {}
    for name, q in c.items():
        if name[0] != "Q":
            continue
        srf = _cross(f, q)
        k = int(np.argmax(np.where(f < (srf or np.inf), q, -np.inf)))
        if 0 < k < len(f) - 1:
            a, b, d = np.polyfit(f[k - 1:k + 2], q[k - 1:k + 2], 2)
            top, at = (float(d - b * b / 4 / a), float(-b / 2 / a)) if a < 0 else (float(q[k]), float(f[k]))
        else:
            top, at = float(q[k]), None  # the peak is at the end of the band: not a peak
        out[name] = dict(peak=top, at=at, srf=srf)
    return out


def table(files, kind, pairs, points):
    """Lines of text: the numbers of each file at the given frequencies, the first file being the reference."""
    lines, done = [], {}
    for label, path in files:
        f, c = curves(path, kind, pairs)
        done[label] = (f, c)
    names = list(next(iter(done.values()))[1])
    base = next(iter(done))
    lines.append(f"differences against {base}")
    for g in points:
        lines.append(f"\n{g:g} GHz" + "".join(f"{n:>22}" for n in names))
        ref = [_at(g, done[base][0], done[base][1][n]) for n in names]
        for label, (f, c) in done.items():
            v = [_at(g, f, c[n]) for n in names]
            if v[0] is None:
                lines.append(f"  {label:<20} not solved near this frequency")
                continue
            cells = [f"{x:12.4g}" + (f" ({_change(x, r, n)})" if label != base and r is not None else "") for x, r, n in zip(v, ref, names)]
            lines.append(f"  {label:<20}" + "".join(f"{x:>22}" for x in cells))
    if kind == "inductor":
        lines.append("\nQ over the band")
        for label, (f, c) in done.items():
            if len(f) < 8:
                lines.append(f"  {label:<20}{len(f)} frequencies are too few to read a peak")
                continue
            for n, p in peaks(f, c).items():
                at = f"{p['peak']:.2f} at {p['at']:.2f} GHz" if p["at"] else "no peak inside the band"
                srf = f"{p['srf']:.2f} GHz" if p["srf"] else "above the band"
                lines.append(f"  {label:<20}{n}: peak {at}, resonance {srf}")
    return "\n".join(lines)


def _change(x, r, name):
    if name.endswith(("dB", "deg")) or name == "k":
        return f"{x - r:+.3g}"
    return f"{100 * (x / r - 1):+.1f}%"
