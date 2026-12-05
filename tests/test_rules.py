"""领域纯函数单测：不依赖数据库。"""

from datetime import date, datetime, time

from app.domain.attendance import expected_bounds, penalties, shift_bounds
from app.common.utils import overlap_minutes


def test_shift_bounds_normal_and_cross_day():
    shift = type("S", (), {"start_time": time(22, 0), "end_time": time(6, 0),
                           "cross_day": 1})()
    start, end = shift_bounds(date(2026, 12, 4), shift)
    assert start == datetime(2026, 12, 4, 22, 0)
    assert end == datetime(2026, 12, 5, 6, 0)


def test_penalties_deduct_flex_and_tolerance():
    shift = type("S", (), {"flexible_minutes": 5, "late_tolerance_minutes": 3,
                           "early_tolerance_minutes": 2})()
    expected = datetime(2026, 12, 4, 9, 0)
    late, early = penalties(
        datetime(2026, 12, 4, 9, 12), datetime(2026, 12, 4, 17, 55),
        expected, datetime(2026, 12, 4, 18, 0), shift,
    )
    assert late == 4          # 12 - 5 - 3
    assert early == 0         # 5 - 5 - 2，已落入容忍区间


def test_expected_bounds_prefers_schedule_points():
    shift = type("S", (), {"start_time": time(22, 0), "end_time": time(6, 0),
                           "cross_day": 1})()
    schedule = type("Sch", (), {
        "shift_start": datetime(2026, 12, 4, 21, 30),
        "shift_end": datetime(2026, 12, 5, 7, 30),
    })()
    assert expected_bounds(date(2026, 12, 4), shift, schedule) == (
        datetime(2026, 12, 4, 21, 30), datetime(2026, 12, 5, 7, 30)
    )
    assert expected_bounds(date(2026, 12, 4), shift, None) == shift_bounds(
        date(2026, 12, 4), shift
    )


def test_group_rules_override_shift():
    shift = type("S", (), {"flexible_minutes": 5, "late_tolerance_minutes": 3,
                           "early_tolerance_minutes": 2})()
    group = type("G", (), {"flexible_minutes": 10, "late_tolerance_minutes": 0,
                           "early_tolerance_minutes": 0})()
    expected = datetime(2026, 12, 4, 9, 0)
    late, early = penalties(
        datetime(2026, 12, 4, 9, 12), datetime(2026, 12, 4, 17, 45),
        expected, datetime(2026, 12, 4, 18, 0), shift, group,
    )
    assert late == 2          # 12 - 10，组级弹性覆盖班次 5 分钟
    assert early == 5         # 15 - 10 - 0


def test_overlap_minutes():
    a1 = datetime(2026, 12, 4, 9, 0)
    a2 = datetime(2026, 12, 4, 18, 0)
    b1 = datetime(2026, 12, 4, 16, 0)
    b2 = datetime(2026, 12, 4, 20, 0)
    assert overlap_minutes(a1, a2, b1, b2) == 120
