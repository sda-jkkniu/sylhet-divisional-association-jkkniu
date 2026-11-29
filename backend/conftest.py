"""Test setup (Phase 6 D7).

Makes the ``backend/`` folder importable so ``app`` can be imported
when pytest runs from this directory.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
