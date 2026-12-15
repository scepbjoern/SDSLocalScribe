"""Use installed fonts for representative offscreen widget measurements on Windows."""

import os

if os.name == "nt" and "WINDIR" in os.environ:
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ["WINDIR"], "Fonts"))
