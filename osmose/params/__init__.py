"""The parameter map: osmose.yaml, and the loader that validates it.

THIS FILE IS LOAD-BEARING, AND ITS ABSENCE WAS A PACKAGING BUG. v1's
osmose_ui/params/ had no __init__.py, so setuptools' `packages.find` never saw
it as a package — which meant loader.py and osmose.yaml were both silently
absent from any built distribution while every source checkout worked
perfectly. The yaml files ship as package data; see pyproject.toml.
"""
