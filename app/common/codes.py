"""业务编号生成：前缀 + yyMMdd + '-' + 当日 5 位流水。

例：LO261210-00001 / OT261210-00014。编号在写入时一次性生成，
唯一索引兜底；并发冲突时重取流水重试。
"""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.common.utils import now
from app.extensions import db

# 连字符用于分隔日期与流水，例如 OT261210-00014
SEPARATOR = "-"


def next_request_no(model, prefix):
    """生成当天该前缀下的下一个业务编号。"""
    day = now().strftime("%y%m%d")
    head = prefix + day + SEPARATOR
    last = db.session.scalar(
        select(func.max(model.request_no)).where(model.request_no.like(head + "%"))
    )
    seq = int(last[-5:]) + 1 if last else 1
    return "%s%05d" % (head, seq)


def assign_request_no(request, prefix):
    """为新建申请单分配业务编号，唯一键冲突时按最新流水重试。"""
    for _ in range(5):
        request.request_no = next_request_no(request.__class__, prefix)
        try:
            db.session.flush()
            return request.request_no
        except IntegrityError:
            db.session.rollback()
            db.session.add(request)
    raise RuntimeError("业务编号生成失败")
