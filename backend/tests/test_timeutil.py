"""时间处理工具单元测试 - 验证UTC与北京时间转换的正确性"""

import datetime
import pytest

from app.utils.timeutil import (
    utcnow,
    to_beijing_str,
    beijing_today_start,
    beijing_date_range,
    to_beijing_datetime,
    get_beijing_hour,
    get_beijing_weekday,
    get_beijing_date_str,
    is_night_time,
    to_utc,
)


class TestUtcNow:
    """测试UTC时间获取"""

    def test_returns_utc_time(self):
        """测试返回UTC时间"""
        result = utcnow()
        assert result.tzinfo == datetime.timezone.utc or result.tzinfo == datetime.UTC

    def test_returns_datetime(self):
        """测试返回datetime对象"""
        result = utcnow()
        assert isinstance(result, datetime.datetime)


class TestToBeijingStr:
    """测试UTC转北京时间字符串"""

    def test_format(self):
        """测试输出格式"""
        utc_time = datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=datetime.UTC)
        result = to_beijing_str(utc_time)
        assert result == "2024-01-01 20:00:00"  # UTC+8

    def test_midnight_boundary(self):
        """测试午夜边界转换"""
        # UTC 23:00 应该转换为北京时间 07:00 次日
        utc_time = datetime.datetime(2024, 1, 1, 23, 0, 0, tzinfo=datetime.UTC)
        result = to_beijing_str(utc_time)
        assert result == "2024-01-02 07:00:00"

    def test_naive_database_value_is_treated_as_utc(self):
        """SQLite returns UTC timestamps without tzinfo."""
        utc_time = datetime.datetime(2024, 1, 1, 12, 0, 0)
        result = to_beijing_str(utc_time)
        assert result == "2024-01-01 20:00:00"


class TestBeijingTodayStart:
    """测试北京时间今天开始时间"""

    def test_returns_utc(self):
        """测试返回UTC时间"""
        result = beijing_today_start()
        assert result.tzinfo == datetime.timezone.utc or result.tzinfo == datetime.UTC

    def test_time_component(self):
        """测试时间部分为北京时间0点"""
        result = beijing_today_start()
        # 转换回北京时间检查
        beijing_tz = datetime.timezone(datetime.timedelta(hours=8))
        local = result.astimezone(beijing_tz)
        assert local.hour == 0
        assert local.minute == 0
        assert local.second == 0


class TestBeijingDateRange:
    """测试日期范围获取"""

    def test_default_7_days(self):
        """测试默认7天范围"""
        start, end = beijing_date_range()
        delta = end - start
        assert delta.days == 7

    def test_custom_days(self):
        """测试自定义天数"""
        start, end = beijing_date_range(days=30)
        delta = end - start
        assert delta.days == 30

    def test_returns_utc(self):
        """测试返回UTC时间"""
        start, end = beijing_date_range()
        assert start.tzinfo == datetime.timezone.utc or start.tzinfo == datetime.UTC
        assert end.tzinfo == datetime.timezone.utc or end.tzinfo == datetime.UTC


class TestGetBeijingHour:
    """测试获取北京时间小时"""

    def test_normal_hour(self):
        """测试正常小时转换"""
        utc_time = datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=datetime.UTC)
        result = get_beijing_hour(utc_time)
        assert result == 20  # UTC+8

    def test_cross_midnight(self):
        """测试跨午夜"""
        utc_time = datetime.datetime(2024, 1, 1, 23, 0, 0, tzinfo=datetime.UTC)
        result = get_beijing_hour(utc_time)
        assert result == 7  # 次日早上7点


class TestIsNightTime:
    """测试夜间判断"""

    def test_night_time(self):
        """测试夜间时间"""
        # 北京时间 22:00
        utc_time = datetime.datetime(2024, 1, 1, 14, 0, 0, tzinfo=datetime.UTC)
        assert is_night_time(utc_time) is True

        # 北京时间 02:00
        utc_time = datetime.datetime(2024, 1, 1, 18, 0, 0, tzinfo=datetime.UTC)
        assert is_night_time(utc_time) is True

    def test_day_time(self):
        """测试白天时间"""
        # 北京时间 10:00
        utc_time = datetime.datetime(2024, 1, 1, 2, 0, 0, tzinfo=datetime.UTC)
        assert is_night_time(utc_time) is False

        # 北京时间 18:00
        utc_time = datetime.datetime(2024, 1, 1, 10, 0, 0, tzinfo=datetime.UTC)
        assert is_night_time(utc_time) is False

    def test_boundary(self):
        """测试边界时间"""
        # 北京时间 06:00 - 不算夜间
        utc_time = datetime.datetime(2024, 1, 1, 22, 0, 0, tzinfo=datetime.UTC)
        assert is_night_time(utc_time) is False

        # 北京时间 22:00 - 算夜间
        utc_time = datetime.datetime(2024, 1, 1, 14, 0, 0, tzinfo=datetime.UTC)
        assert is_night_time(utc_time) is True


class TestToUtc:
    """测试转换为UTC时间"""

    def test_with_timezone(self):
        """测试带时区的时间转换"""
        beijing_tz = datetime.timezone(datetime.timedelta(hours=8))
        beijing_time = datetime.datetime(2024, 1, 1, 20, 0, 0, tzinfo=beijing_tz)
        result = to_utc(beijing_time)
        assert result.hour == 12  # 20:00 - 8 = 12:00 UTC

    def test_without_timezone(self):
        """测试无时区的时间转换（假设为北京时间）"""
        naive_time = datetime.datetime(2024, 1, 1, 20, 0, 0)
        result = to_utc(naive_time)
        assert result.hour == 12  # 假设为北京时间，转换为UTC


class TestGetBeijingWeekday:
    """测试获取星期"""

    def test_weekdays(self):
        """测试星期转换"""
        # 周一 (Monday)
        utc_time = datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=datetime.UTC)
        result = get_beijing_weekday(utc_time)
        assert result == "周一"

        # 周日 (Sunday)
        utc_time = datetime.datetime(2024, 1, 7, 12, 0, 0, tzinfo=datetime.UTC)
        result = get_beijing_weekday(utc_time)
        assert result == "周日"
