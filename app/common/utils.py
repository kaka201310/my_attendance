"""无副作用的通用工具：时间、Decimal、区间计算。"""

from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP


def now():
    return datetime.now().replace(microsecond=0)


def parse_dt(value):
    if isinstance(value, datetime):
        return value.replace(microsecond=0)
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    return datetime.strptime(str(value), "%Y-%m-%d %H:%M:%S")


def parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def D(value):
    return Decimal(str(value or 0))


def money(value):
    return D(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def hours_between(start, end):
    """时间区间折算小时，最小 0。"""
    return money(max(0, (end - start).total_seconds()) / 3600)


def overlap_minutes(a1, a2, b1, b2):
    """两个闭区间的重叠分钟数。"""
    start, end = max(a1, b1), min(a2, b2)
    return max(0, int((end - start).total_seconds() // 60))


def daterange(start, end):
    """生成 [start, end] 的日期序列。"""
    current = parse_date(start)
    last = parse_date(end)
    while current <= last:
        yield current
        current += timedelta(days=1)
