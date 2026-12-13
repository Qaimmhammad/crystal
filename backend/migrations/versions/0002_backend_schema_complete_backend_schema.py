"""complete backend schema

Revision ID: 0002_backend_schema
Revises: 0001_initial_schema
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0002_backend_schema'
down_revision = '0001_initial_schema'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'feedback',
        sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column('submission_id', sa.Uuid(), nullable=False),
        sa.Column('kind', sa.String(length=12), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=True),
        sa.Column('contact_number', sa.String(length=32), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('complaint', 'suggestion')", name='ck_feedback_kind'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('submission_id'),
    )
    op.create_table(
        'incoming_questions',
        sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column('submission_id', sa.Uuid(), nullable=False),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('submission_id'),
    )
    op.create_table(
        'site_settings',
        sa.Column('id', sa.Integer(), autoincrement=False, nullable=False),
        sa.Column('content', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint('id = 1', name='ck_site_settings_single_row'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_table(
        'social_accounts',
        sa.Column('id', sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column('platform', sa.String(length=24), nullable=False),
        sa.Column('custom_platform', sa.String(length=64), nullable=True),
        sa.Column('label', sa.String(length=120), nullable=False),
        sa.Column('url', sa.String(length=2083), nullable=False),
        sa.Column('visible', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('sort_order', sa.Integer(), server_default='0', nullable=False),
        sa.CheckConstraint('sort_order >= 0', name='ck_social_accounts_sort_order'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_table(
        'admin_sessions',
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('admin_id', sa.Integer(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['admin_id'], ['admin_users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('token_hash'),
    )
    op.create_index(op.f('ix_admin_sessions_admin_id'), 'admin_sessions', ['admin_id'], unique=False)
    op.create_index(op.f('ix_admin_sessions_expires_at'), 'admin_sessions', ['expires_at'], unique=False)
    op.create_table(
        'analytics_events',
        sa.Column('event_id', sa.Uuid(), nullable=False),
        sa.Column('session_id', sa.Uuid(), nullable=False),
        sa.Column('kind', sa.String(length=24), nullable=False),
        sa.Column('department_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("(kind IN ('visit', 'gini_click') AND department_id IS NULL) OR (kind IN ('department_view', 'call_click', 'whatsapp_click') AND department_id IS NOT NULL)", name='ck_analytics_event_target'),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ),
        sa.PrimaryKeyConstraint('event_id'),
    )
    op.create_index(op.f('ix_analytics_events_created_at'), 'analytics_events', ['created_at'], unique=False)
    op.create_index('uq_analytics_department_session', 'analytics_events', ['session_id', 'department_id'], unique=True, postgresql_where=sa.text("kind = 'department_view'"))
    op.create_index('uq_analytics_visit_session', 'analytics_events', ['session_id'], unique=True, postgresql_where=sa.text("kind = 'visit'"))
    op.create_table(
        'faq_entries',
        sa.Column('question_id', sa.Integer(), nullable=False),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('answer', sa.Text(), nullable=False),
        sa.Column('published', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['question_id'], ['incoming_questions.id'], ),
        sa.PrimaryKeyConstraint('question_id'),
    )


def downgrade() -> None:
    op.drop_table('faq_entries')
    op.drop_index('uq_analytics_visit_session', table_name='analytics_events', postgresql_where=sa.text("kind = 'visit'"))
    op.drop_index('uq_analytics_department_session', table_name='analytics_events', postgresql_where=sa.text("kind = 'department_view'"))
    op.drop_index(op.f('ix_analytics_events_created_at'), table_name='analytics_events')
    op.drop_table('analytics_events')
    op.drop_index(op.f('ix_admin_sessions_expires_at'), table_name='admin_sessions')
    op.drop_index(op.f('ix_admin_sessions_admin_id'), table_name='admin_sessions')
    op.drop_table('admin_sessions')
    op.drop_table('social_accounts')
    op.drop_table('site_settings')
    op.drop_table('incoming_questions')
    op.drop_table('feedback')
