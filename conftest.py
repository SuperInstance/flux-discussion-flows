"""Make the repository importable for the test suite.

The module under test lives outside an installed package, so the directory
that holds it is put on sys.path before pytest imports the test modules.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
