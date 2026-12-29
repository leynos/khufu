"""Present an observation-only terminal view over existing application APIs.

The TUI is the only package allowed to depend on espressoTUI. It must not add
an execution path or become a dependency of machine-facing packages. These
edges are checked by ``tests/import_boundaries.py``.
"""
