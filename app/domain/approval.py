"""通用审批状态机：请假 / 加班 / 补卡 / 调班共用。

状态流转：draft -> pending -> approved / rejected；pending -> cancelled。
领域层只改对象状态并落审批流水，事务提交由调用方 Service 负责。
"""

from sqlalchemy import select

from app.common.errors import BadRequestError, ConflictError
from app.common.utils import now
from app.extensions import db
from app.models.auth import User
from app.models.support import Approval


def submit(request, biz_type):
    if request.status != "draft":
        raise ConflictError("仅草稿单据可以提交")
    request.status = "pending"
    db.session.flush()
    return request


def decide(request, biz_type, action, approver_id, comment=None, on_approved=None):
    """审批通过 / 驳回；on_approved 为通过后的业务回调。"""
    if request.status != "pending":
        raise ConflictError("单据不在待审批状态")
    if action not in ("approve", "reject"):
        raise BadRequestError("审批动作只能是 approve 或 reject")

    request.approver_id = approver_id
    request.approve_comment = comment
    request.approved_at = now()
    request.status = "approved" if action == "approve" else "rejected"

    db.session.add(Approval(
        biz_type=biz_type, biz_id=request.id, node=1,
        approver_id=approver_id, action=action, comment=comment, acted_at=now(),
    ))
    db.session.flush()

    if action == "approve" and on_approved:
        on_approved()
    return request


def history(biz_type, biz_id):
    """审批流水：按节点排序，附带审批人姓名，供申请详情页展示进度。"""
    rows = db.session.scalars(
        select(Approval)
        .where(Approval.biz_type == biz_type, Approval.biz_id == biz_id)
        .order_by(Approval.node, Approval.id)
    ).all()
    names = {}
    approver_ids = {row.approver_id for row in rows}
    if approver_ids:
        for user in db.session.scalars(select(User).where(User.id.in_(approver_ids))).all():
            names[user.id] = user.real_name or user.username
    return [{**row.to_dict(), "approver_name": names.get(row.approver_id)} for row in rows]


def cancel(request, on_cancelled=None):
    if request.status not in ("draft", "pending"):
        raise ConflictError("当前状态不可撤销")
    request.status = "cancelled"
    db.session.flush()
    if on_cancelled:
        on_cancelled()
    return request
