"""The offline generators accept validated building records in meters."""

from . import arch_passage_v1, facade_v1, hall_v1, span_v1

GENERATORS = {
    "facade_v1": facade_v1,
    "hall_v1": hall_v1,
    "span_v1": span_v1,
    "arch_passage_v1": arch_passage_v1,
}


def generate(record, style, params, ctx, mesh, lod):
    generator = GENERATORS[record["build"]["id"]]
    generator.generate(record, style, params, ctx, mesh, lod)
    if ctx.traits:
        from .trait_roof import decorate

        decorate(record, ctx, mesh, lod)
