"""全局扩展实例：此处只创建，不绑定具体应用。"""

from apscheduler.schedulers.background import BackgroundScheduler
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
scheduler = BackgroundScheduler(timezone="Asia/Shanghai", daemon=True)
