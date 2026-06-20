"""时间处理工具函数 - 统一UTC与北京时间转换。

参考文档：docs/后端开发方案.md 第3.4节

统一原则：数据库存储UTC，API响应返回北京时间字符串，计算不得跨时区。
"""

import datetime


def utcnow() -> datetime.datetime:
    """获取当前UTC时间。"""
    return datetime.datetime.now(datetime.UTC)


def to_beijing_str(dt: datetime.datetime) -> str:
    """将UTC时间转换为北京时间字符串。
    
    Args:
        dt: UTC时间对象
        
    Returns:
        北京时间字符串，格式："YYYY-MM-DD HH:MM:SS"
    """
    if dt.tzinfo is None:
        # SQLite removes tzinfo from stored UTC timestamps.
        dt = dt.replace(tzinfo=datetime.UTC)
    beijing_tz = datetime.timezone(datetime.timedelta(hours=8))
    local = dt.astimezone(beijing_tz)
    return local.strftime("%Y-%m-%d %H:%M:%S")


def beijing_today_start() -> datetime.datetime:
    """获取北京时间今天0点对应的UTC时间。
    
    Returns:
        UTC时间对象，表示北京时间今天00:00:00
    """
    beijing_now = datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=8)
    today_start = beijing_now.replace(hour=0, minute=0, second=0, microsecond=0)
    return today_start - datetime.timedelta(hours=8)  # 转回 UTC


def beijing_date_range(days: int = 7) -> tuple[datetime.datetime, datetime.datetime]:
    """获取过去N天的时间范围（北京时间）。
    
    Args:
        days: 天数，默认为7天
        
    Returns:
        (start_time, end_time): 时间范围的开始和结束（均为UTC时间）
    """
    end_time = beijing_today_start() + datetime.timedelta(days=1)
    start_time = end_time - datetime.timedelta(days=days)
    return start_time, end_time


def to_beijing_datetime(dt: datetime.datetime) -> datetime.datetime:
    """将UTC时间转换为北京时间datetime对象。"""
    beijing_tz = datetime.timezone(datetime.timedelta(hours=8))
    return dt.astimezone(beijing_tz)


def get_beijing_hour(dt: datetime.datetime) -> int:
    """获取UTC时间对应的北京时间小时。"""
    beijing_tz = datetime.timezone(datetime.timedelta(hours=8))
    local = dt.astimezone(beijing_tz)
    return local.hour


def get_beijing_weekday(dt: datetime.datetime) -> str:
    """获取UTC时间对应的北京时间星期。"""
    weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    beijing_tz = datetime.timezone(datetime.timedelta(hours=8))
    local = dt.astimezone(beijing_tz)
    return weekdays[local.weekday()]


def get_beijing_date_str(dt: datetime.datetime) -> str:
    """获取UTC时间对应的北京时间日期字符串。"""
    beijing_tz = datetime.timezone(datetime.timedelta(hours=8))
    local = dt.astimezone(beijing_tz)
    return local.strftime("%Y-%m-%d")


def is_night_time(dt: datetime.datetime = None) -> bool:
    """判断当前时间是否为夜间（北京时间22:00-06:00）。"""
    if dt is None:
        dt = utcnow()
    hour = get_beijing_hour(dt)
    return hour >= 22 or hour < 6


def to_utc(dt: datetime.datetime) -> datetime.datetime:
    """将任意时区的时间转换为UTC时间。"""
    if dt.tzinfo is None:
        # 如果没有时区信息，假设为北京时间
        return dt.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=8))).astimezone(datetime.UTC)
    return dt.astimezone(datetime.UTC)
