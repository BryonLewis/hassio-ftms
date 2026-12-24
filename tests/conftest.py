"""Load the platforms without starting the Bluetooth integration."""

import sys
from pathlib import Path
from types import ModuleType

package = ModuleType("ftms")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components" / "ftms")]
sys.modules["ftms"] = package
