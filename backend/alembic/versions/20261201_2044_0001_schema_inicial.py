"""schema inicial

Revision ID: 0001
Revises: 
Create Date: 2026-12-01 20:44:20.992939
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('app_settings',
    sa.Column('id', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('list_frozen', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('draw_done_at', sa.DateTime(), nullable=True),
    sa.Column('final_message_sent_at', sa.DateTime(), nullable=True),
    sa.CheckConstraint('id = 1', name=op.f('ck_app_settings_single_row')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_app_settings'))
    )
    op.create_table('member',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('phone', sa.String(length=11), nullable=False),
    sa.Column('gift_ideas', sa.String(length=300), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('join_token', sa.String(length=64), nullable=False),
    sa.Column('draw_token', sa.String(length=64), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('confirmed_at', sa.DateTime(), nullable=True),
    sa.Column('drawn_at', sa.DateTime(), nullable=True),
    sa.Column('msg_sent_at', sa.DateTime(), nullable=True),
    sa.Column('msg_accepted_at', sa.DateTime(), nullable=True),
    sa.CheckConstraint("status IN ('presented', 'confirmed', 'drawed', 'msg_sent', 'msg_accepted')", name=op.f('ck_member_status_valid')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_member')),
    sa.UniqueConstraint('draw_token', name=op.f('uq_member_draw_token')),
    sa.UniqueConstraint('join_token', name=op.f('uq_member_join_token')),
    sa.UniqueConstraint('phone', name=op.f('uq_member_phone'))
    )
    op.create_table('assignment',
    sa.Column('giver_id', sa.Integer(), nullable=False),
    sa.Column('receiver_id', sa.Integer(), nullable=False),
    sa.CheckConstraint('giver_id <> receiver_id', name=op.f('ck_assignment_no_self_draw')),
    sa.ForeignKeyConstraint(['giver_id'], ['member.id'], name=op.f('fk_assignment_giver_id_member')),
    sa.ForeignKeyConstraint(['receiver_id'], ['member.id'], name=op.f('fk_assignment_receiver_id_member')),
    sa.PrimaryKeyConstraint('giver_id', name=op.f('pk_assignment')),
    sa.UniqueConstraint('receiver_id', name=op.f('uq_assignment_receiver_id'))
    )
    op.create_table('exclusion',
    sa.Column('member_id', sa.Integer(), nullable=False),
    sa.Column('excluded_member_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['excluded_member_id'], ['member.id'], name=op.f('fk_exclusion_excluded_member_id_member'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['member_id'], ['member.id'], name=op.f('fk_exclusion_member_id_member'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('member_id', 'excluded_member_id', name=op.f('pk_exclusion'))
    )
    op.create_table('message_log',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('member_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=24), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('provider_message_id', sa.String(length=128), nullable=True),
    sa.Column('error', sa.String(length=255), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("kind IN ('join_confirmation', 'draw_result', 'final')", name=op.f('ck_message_log_kind_valid')),
    sa.CheckConstraint("status IN ('queued', 'sent', 'delivered', 'read', 'failed')", name=op.f('ck_message_log_status_valid')),
    sa.ForeignKeyConstraint(['member_id'], ['member.id'], name=op.f('fk_message_log_member_id_member'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_message_log'))
    )
    op.create_index(op.f('ix_message_log_member_id'), 'message_log', ['member_id'], unique=False)
    op.create_index(op.f('ix_message_log_provider_message_id'), 'message_log', ['provider_message_id'], unique=False)
    op.execute("INSERT INTO app_settings (id, list_frozen) VALUES (1, false)")


def downgrade() -> None:
    op.drop_table('message_log')
    op.drop_table('exclusion')
    op.drop_table('assignment')
    op.drop_table('member')
    op.drop_table('app_settings')
