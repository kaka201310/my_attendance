from flask import Blueprint

bp = Blueprint("overtime", __name__)

from . import routes  # noqa: E402,F401
