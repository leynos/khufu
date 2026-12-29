"""Coordinate domain decisions with explicitly supplied effect ports.

Application services may use domain contracts and ports. Adapters and clients
implement the effects at the outer boundary. Keep this package independent of
those implementations and of terminal presentation. See
``tests/import_boundaries.py`` for the enforced dependency direction.
"""
