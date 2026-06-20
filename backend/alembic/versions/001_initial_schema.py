"""initial schema

Revision ID: 001_initial_schema
Revises: 
Create Date: 2024-01-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '001_initial_schema'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """创建初始表结构"""
    # study_session 表
    op.create_table(
        'study_session',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('start_time', sa.DateTime(), nullable=False),
        sa.Column('end_time', sa.DateTime(), nullable=True),
        sa.Column('duration_min', sa.Integer(), nullable=True),
        sa.Column('state', sa.String(length=20), nullable=False),
        sa.Column('summary', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_study_session_start', 'study_session', ['start_time'])

    # sensor_record 表
    op.create_table(
        'sensor_record',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=True),
        sa.Column('device_id', sa.String(length=50), nullable=True),
        sa.Column('ambient_light_lux', sa.Integer(), nullable=True),
        sa.Column('person_present', sa.Boolean(), nullable=True),
        sa.Column('head_down', sa.Boolean(), nullable=True),
        sa.Column('head_down_duration_s', sa.Integer(), nullable=True),
        sa.Column('focus_score', sa.Integer(), nullable=True),
        sa.Column('offline', sa.Boolean(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_sensor_session', 'sensor_record', ['session_id'])
    op.create_index('idx_sensor_time', 'sensor_record', ['created_at'])

    # light_control_log 表
    op.create_table(
        'light_control_log',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=True),
        sa.Column('mode', sa.String(length=20), nullable=False),
        sa.Column('brightness', sa.Integer(), nullable=True),
        sa.Column('color', sa.String(length=7), nullable=True),
        sa.Column('effect', sa.String(length=20), nullable=True),
        sa.Column('source', sa.String(length=10), nullable=False),
        sa.Column('trigger_reason', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_light_session', 'light_control_log', ['session_id'])

    # ai_advice_log 表
    op.create_table(
        'ai_advice_log',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=True),
        sa.Column('user_input', sa.Text(), nullable=True),
        sa.Column('detected_state', sa.String(length=20), nullable=True),
        sa.Column('advice', sa.Text(), nullable=True),
        sa.Column('light_mode', sa.String(length=20), nullable=True),
        sa.Column('brightness', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_ai_session', 'ai_advice_log', ['session_id'])


def downgrade() -> None:
    """删除所有表"""
    op.drop_table('ai_advice_log')
    op.drop_table('light_control_log')
    op.drop_table('sensor_record')
    op.drop_table('study_session')