"""数据库索引管理工具。

参考文档：docs/后端开发方案.md 第3.3节

索引策略：只为高频查询字段建索引，当前数据规模下单列索引足够。
"""

from sqlalchemy import text
from app.database import engine


def create_indexes():
    """创建所有必要的数据库索引。"""
    indexes = [
        ("study_session", "idx_study_session_start", "start_time"),
        ("sensor_record", "idx_sensor_session", "session_id"),
        ("sensor_record", "idx_sensor_time", "created_at"),
        ("light_control_log", "idx_light_session", "session_id"),
        ("ai_advice_log", "idx_ai_session", "session_id"),
    ]
    
    with engine.connect() as conn:
        for table_name, index_name, column_name in indexes:
            # 先检查索引是否存在
            result = conn.execute(
                text(f"SHOW INDEX FROM {table_name} WHERE Key_name = :index_name"),
                {"index_name": index_name}
            )
            if result.fetchone() is not None:
                print(f"✅ 索引 {index_name} 已存在，跳过")
                continue
            
            # 创建索引
            try:
                conn.execute(text(f"CREATE INDEX {index_name} ON {table_name}({column_name})"))
                conn.commit()
                print(f"✅ 索引创建成功: {index_name}")
            except Exception as e:
                print(f"❌ 索引创建失败: {index_name}")
                print(f"   错误: {e}")


def check_indexes():
    """检查所有索引是否存在。"""
    index_checks = [
        ("study_session", "idx_study_session_start"),
        ("sensor_record", "idx_sensor_session"),
        ("sensor_record", "idx_sensor_time"),
        ("light_control_log", "idx_light_session"),
        ("ai_advice_log", "idx_ai_session"),
    ]
    
    with engine.connect() as conn:
        for table_name, index_name in index_checks:
            try:
                result = conn.execute(
                    text(f"SHOW INDEX FROM {table_name} WHERE Key_name = :index_name"),
                    {"index_name": index_name}
                )
                exists = result.fetchone() is not None
                if exists:
                    print(f"✅ 索引 {index_name} 已存在于表 {table_name}")
                else:
                    print(f"❌ 索引 {index_name} 不存在于表 {table_name}")
            except Exception as e:
                print(f"❌ 检查索引失败: {index_name}")
                print(f"   错误: {e}")


def drop_indexes():
    """删除所有索引（用于调试）。"""
    indexes = [
        ("study_session", "idx_study_session_start"),
        ("sensor_record", "idx_sensor_session"),
        ("sensor_record", "idx_sensor_time"),
        ("light_control_log", "idx_light_session"),
        ("ai_advice_log", "idx_ai_session"),
    ]
    
    with engine.connect() as conn:
        for table_name, index_name in indexes:
            try:
                conn.execute(text(f"DROP INDEX {index_name} ON {table_name}"))
                conn.commit()
                print(f"✅ 索引删除成功: {index_name}")
            except Exception as e:
                print(f"❌ 索引删除失败: {index_name}")
                print(f"   错误: {e}")


if __name__ == "__main__":
    print("=== 检查索引状态 ===")
    check_indexes()
    
    print("\n=== 创建索引 ===")
    create_indexes()
    
    print("\n=== 再次检查索引状态 ===")
    check_indexes()