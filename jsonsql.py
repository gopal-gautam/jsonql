#!/usr/bin/env python3
"""Convenience wrapper — ``python jsonsql.py data.json "SELECT ..."``."""

import sys
from jsonsql.cli import main

sys.exit(main())
