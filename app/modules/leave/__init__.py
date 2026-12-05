from flask import Blueprint

bp = Blueprint("leave", __name__)

from . import routes  # noqa: E402,F401
