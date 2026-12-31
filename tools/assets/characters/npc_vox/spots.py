"""Round spots scattered over a body: Cell's carapace, a sabretooth's fur."""
import numpy as np


def _hash(a, b, c, seed):
    v = np.sin(a * 12.9898 + b * 78.233 + c * 37.719 + seed * 4.581) * 43758.5453
    return v - np.floor(v)


def spots(X, Y, Z, cell=1.3, r=0.42, density=0.55, seed=0.0):
    """Jittered round spots (Cell's carapace dots) in whatever frame X, Y, Z are."""
    fx, fy, fz = np.floor(X / cell), np.floor(Y / cell), np.floor(Z / cell)
    h = _hash(fx, fy, fz, seed)
    j = cell * 0.5 - r - 0.02
    cx = (fx + 0.5) * cell + (_hash(fx, fy, fz, seed + 1.0) - 0.5) * 2.0 * j
    cy = (fy + 0.5) * cell + (_hash(fx, fy, fz, seed + 2.0) - 0.5) * 2.0 * j
    cz = (fz + 0.5) * cell + (_hash(fx, fy, fz, seed + 3.0) - 0.5) * 2.0 * j
    d2 = (X - cx) ** 2 + (Y - cy) ** 2 + (Z - cz) ** 2
    return (h < density) & (d2 < r * r)
