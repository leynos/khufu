"""Implement application ports with concrete operating-system and service I/O.

Adapters sit outside the application and domain packages. They may implement
ports and use lower-level clients, while application services depend on the
port contracts instead of these implementations. Their static import edges
are checked by ``tests/import_boundaries.py``.
"""
