"""Configuración de pytest: hace importable el paquete src desde los tests."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
