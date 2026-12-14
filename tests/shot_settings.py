import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from PySide6.QtWidgets import QApplication
app = QApplication([])
from pct.ui import theme; theme.apply(app)
from pct import paths
from pct.vault import Vault
from pct.engine import Models
from pct.ui.dialogs import SettingsDialog
from pct.ui.vault_dialogs import SetupDialog
v = Vault(paths.vault_dir()); s = paths.load_settings()
d = SettingsDialog(s, v, Models()); d.resize(640, 600); d.show(); app.processEvents()
tabs = d.findChild(__import__("PySide6.QtWidgets", fromlist=["QTabWidget"]).QTabWidget)
d.grab().save(str(_paths.SHOTS / "50_settings_general.png"))
tabs.setCurrentIndex(1); app.processEvents(); d.grab().save(str(_paths.SHOTS / "51_settings_privacy.png"))
w = SetupDialog(v, s); w.resize(700, 640); w.show(); app.processEvents()
w.stack.setCurrentIndex(SetupDialog.PREFS); app.processEvents(); w.grab().save(str(_paths.SHOTS / "52_wizard_prefs.png"))
print("ok")
