"""The tests work in a folder of their own, never in "private"."""
import os
import tempfile

os.environ["BRAND_WATCH_FOLDER"] = tempfile.mkdtemp(prefix="brand-watch-test-")
