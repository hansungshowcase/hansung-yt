# -*- coding: utf-8 -*-
from http.server import BaseHTTPRequestHandler
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEBAPP = ROOT / "webapp"
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from server import Handler as _BaseHandler  # noqa: E402


class handler(_BaseHandler, BaseHTTPRequestHandler):
    pass
