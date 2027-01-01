"""Describe typed boundaries through which application services request I/O.

Ports are contracts consumed by application services and implemented by
adapters. Keep them independent of concrete adapters and clients. The allowed
dependency direction is enforced by ``tests/import_boundaries.py``.
"""
