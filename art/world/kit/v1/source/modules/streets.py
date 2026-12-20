"""Original low-poly street fittings. Local Z starts at the rear edge.

SPDX-License-Identifier: GPL-3.0-only
"""

from math import cos, pi, sin

from mesh import Mesh

STREET_MODULES = {
    "lamp_01": (1.5, 6, 0.35),
    "signal_01": (1.1, 0.45, 0.3),
    "sign_board_01": (1.2, 0.8, 0.08),
    "pole_01": (0.25, 7, 0.25),
    "cabinet_01": (0.8, 1.4, 0.5),
    "bollard_01": (0.15, 0.85, 0.15),
    "broadleaf_01": (1, 1, 1),
    "conifer_01": (1, 1, 1),
    "bamboo_01": (1, 1, 1),
}

STEEL = "#52616A"
PALE = "#CCD5D4"


def _plant(mesh, kind, near):
    """Layer faceted crowns over a short bare trunk."""

    def crown(x, z, lo, hi, radius, shade, peak=0.45):
        sides = 8 if near else 4
        ring = [
            (
                x + radius * cos(i * 2 * pi / sides),
                lo + (hi - lo) * peak,
                z + radius * sin(i * 2 * pi / sides),
            )
            for i in range(sides)
        ]
        for a, b in zip(ring, ring[1:] + ring[:1]):
            mesh.tri(a, (x, hi, z), b, "FOLIAGE", shade)
            mesh.tri(b, (x, lo, z), a, "FOLIAGE", "#536A4A")

    if kind == "bamboo_01":
        for x, z, h in ((0, 0.5, 1), (-0.26, 0.41, 0.89), (0.24, 0.57, 0.81)):
            mesh.box((x, h * 0.41, z), (0.037, h * 0.82, 0.037), "BARK", "#94A555")
            crown(x, z, h * 0.5, h, 0.22, "#94AA60")
            if near:
                crown(x, z, h * 0.3, h * 0.74, 0.24, "#778F50")
        return
    mesh.box((0, 0.25, 0.5), (0.084, 0.5, 0.084), "BARK", "#786253")
    if kind == "conifer_01":
        crown(0, 0.5, 0.17, 0.76 if near else 1, 0.5, "#487066", 0.13)
        if near:
            crown(0, 0.5, 0.41, 0.89, 0.39, "#557A67", 0.15)
            crown(0, 0.5, 0.64, 1, 0.24, "#678563", 0.12)
    else:
        crown(0, 0.5, 0.26, 1, 0.5, "#769455")
        if near:
            crown(-0.18, 0.56, 0.38, 0.94, 0.32, "#839F54")
            crown(0.19, 0.43, 0.32, 0.88, 0.31, "#68894B")


def street_module(name, lod):
    m = Mesh()
    near = lod == "near"

    def box(x, y, z, w, h, d, shade=STEEL, material="METAL"):
        m.box((x, y, z), (w, h, d), material, shade)

    if name == "lamp_01":
        box(-0.6, 2.9, 0.175, 0.105, 5.8, 0.105)
        box(-0.6, 0.32, 0.175, 0.3, 0.64, 0.29)
        box(0.01, 5.79, 0.175, 1.32, 0.115, 0.12)
        box(0.37, 5.88, 0.175, 0.76, 0.24, 0.35)
        box(0.39, 5.735, 0.175, 0.66, 0.05, 0.3, "#FFEBB4", "SOLID")
        if near:
            m.beam((-0.6, 5.17, 0.175), (0.18, 5.79, 0.175), 0.065, "METAL", STEEL)
            box(-0.6, 0.7, 0.175, 0.13, 0.09, 0.13, PALE)
    elif name == "signal_01":
        box(0, 0.225, 0.095, 1.1, 0.45, 0.19)
        for x, color in zip((-0.355, 0, 0.355), ("#6F9385", "#9B884D", "#A55945")):
            box(x, 0.215, 0.209, 0.236, 0.236, 0.038, color, "SOLID")
            if near:
                box(x, 0.36, 0.245, 0.3, 0.03, 0.11)
    elif name == "sign_board_01":
        box(0, 0.4, 0.029, 1.2, 0.8, 0.058, PALE)
        box(0, 0.4, 0.065, 1.13, 0.73, 0.014, "#306387", "SOLID")
        if near:
            for s in (-1, 1):
                box(0.18 * s, 0.40, 0.076, 0.043, 0.44, 0.008, PALE)
            box(0, 0.46, 0.076, 0.36, 0.035, 0.008, PALE)
    elif name == "pole_01":
        box(0, 3.5, 0.125, 0.21, 7, 0.21, "#9B9FA2", "CONCRETE")
        if near:
            for y in (0.45, 0.75, 5.5, 6.4):
                box(0, y, 0.125, 0.25, 0.1, 0.25, STEEL if y > 1 else "#E8B949")
    elif name == "cabinet_01":
        box(0, 0.7, 0.23, 0.765, 1.4, 0.46, PALE)
        box(0, 0.08, 0.25, 0.8, 0.16, 0.5)
        if near:
            box(0, 0.76, 0.47, 0.72, 1.16, 0.02, "#A8B6B7")
            for i in range(5):
                box(0, 1.04 + i * 0.05, 0.49, 0.51, 0.016, 0.02)
            box(0.29, 0.78, 0.49, 0.03, 0.12, 0.02)
    elif name == "bollard_01":
        box(0, 0.425, 0.075, 0.13, 0.85, 0.13, "#BA532F")
        if near:
            for y in (0.55, 0.71):
                box(0, y, 0.075, 0.15, 0.078, 0.15, "#FFEFBE")
    else:
        _plant(m, name, near)
    return m
