"""Legacy re-export.

Top-level index.py is the real Vercel entrypoint; this module keeps
`from api.index import app` working.
"""

from index import app  # noqa: F401
