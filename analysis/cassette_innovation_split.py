"""R279. Factor changes into a presence decision and a separate direction."""

from analysis.cassette_innovation import LAUNCHES, SENSORS, fields, measure
from analysis.cassette_innovation_cone import split
from analysis.cassette_innovation_null import project
from simulations.cassette_frame_null import basis


METHODS = ('current', 'dark2', 'pair2', 'difference2')
MODES = ('light', 'all', 'mixed', 'tangent')
TANGENT = 1e-5


def sweep(panels, axes):
    tiny = measure(fields(basis(sources=SENSORS), (TANGENT,)), 1.)
    for launch in LAUNCHES:
        for drive in (0, 1):
            for method in METHODS:
                arguments = project(panels, axes, launch, drive, method)
                tangent = project((tiny, *panels[1:]), axes, launch, drive, method)[1]
                for mode in MODES:
                    yield dict(launch=launch, drive_ms=4 * drive, reader=method,
                               **split(*arguments, mode, tangent=tangent))