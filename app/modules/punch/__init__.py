from flask import Blueprint

bp = Blueprint("punch", __name__)

from . import routes  # noqa: E402,F401
