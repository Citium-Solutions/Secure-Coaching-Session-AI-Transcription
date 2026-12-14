import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from pct import offline; offline.enable()
from PySide6.QtWidgets import QApplication
app = QApplication([])
from pct.ui import theme; theme.apply(app)
from pct import paths
from pct.vault import Vault
from pct.ui.dialogs import AboutDialog
from pct.ui.vault_dialogs import SetupDialog, UnlockDialog
out = str(_paths.SHOTS); os.makedirs(out, exist_ok=True)
d = AboutDialog(); d.resize(640, 560); d.show(); app.processEvents(); d.grab().save(f"{out}/about.png")
v = Vault(paths.vault_dir())
s = SetupDialog(v, paths.load_settings()); s.show(); app.processEvents(); s.grab().save(f"{out}/welcome.png")
v2 = Vault(paths.vault_dir()); v2.create("x passphrase"); v2.lock() if hasattr(v2, "lock") else None
u = UnlockDialog(v2); u.show(); app.processEvents(); u.grab().save(f"{out}/unlock.png")
print("ok")
