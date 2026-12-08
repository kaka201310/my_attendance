"""测试环境统一关闭日报异步 worker，避免后台任务干扰断言。"""

import os

os.environ["RECALC_WORKER_ENABLED"] = "0"
