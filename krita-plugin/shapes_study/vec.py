"""Small 3D math helpers on plain tuples. Krita's bundled Python has no NumPy."""
from math import sin, cos, sqrt, radians


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def length(a):
    return sqrt(dot(a, a))


def normalize(a):
    n = length(a)
    if n < 1e-12:
        return (0.0, 0.0, 1.0)
    return (a[0] / n, a[1] / n, a[2] / n)


def mat_mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def mat_vec(m, v):
    return (dot(m[0], v), dot(m[1], v), dot(m[2], v))


def transpose(m):
    return tuple(tuple(m[j][i] for j in range(3)) for i in range(3))


def rot_x(deg):
    c, s = cos(radians(deg)), sin(radians(deg))
    return ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))


def rot_y(deg):
    c, s = cos(radians(deg)), sin(radians(deg))
    return ((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c))


def rot_z(deg):
    c, s = cos(radians(deg)), sin(radians(deg))
    return ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0))


def rotate_axis(v, axis, angle):
    """Rodrigues rotation of v around a unit axis (radians)."""
    c, s = cos(angle), sin(angle)
    k = axis
    kxv = cross(k, v)
    kdv = dot(k, v) * (1.0 - c)
    return (v[0] * c + kxv[0] * s + k[0] * kdv,
            v[1] * c + kxv[1] * s + k[1] * kdv,
            v[2] * c + kxv[2] * s + k[2] * kdv)


def perpendicular_basis(n):
    """Two unit vectors that, with n, form an orthonormal basis."""
    helper = (0.0, 1.0, 0.0) if abs(n[1]) < 0.9 else (1.0, 0.0, 0.0)
    u = normalize(cross(helper, n))
    v = cross(n, u)
    return u, v
