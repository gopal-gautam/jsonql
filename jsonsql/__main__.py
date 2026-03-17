"""Allow running as ``python -m jsonsql``."""

import sys
from jsonsql.cli import main

sys.exit(main())
