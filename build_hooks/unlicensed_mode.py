"""PyInstaller runtime hook for the internal no-license build only."""
import sys

sys.TRANSCORE_LICENSE_REQUIRED = False
