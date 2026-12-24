"""pistas e chat do whatsapp

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24 18:11:34.182192
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('clue',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('giver_id', sa.Integer(), nullable=False),
    sa.Column('receiver_id', sa.Integer(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('provider_message_id', sa.String(length=128), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('send_after', sa.DateTime(), nullable=False),
    sa.Column('sent_at', sa.DateTime(), nullable=True),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('ack_sent_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['giver_id'], ['member.id'], name=op.f('fk_clue_giver_id_member')),
    sa.ForeignKeyConstraint(['receiver_id'], ['member.id'], name=op.f('fk_clue_receiver_id_member')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_clue')),
    sa.UniqueConstraint('provider_message_id', name=op.f('uq_clue_provider_message_id'))
    )
    op.add_column('member', sa.Column('last_inbound_at', sa.DateTime(), nullable=True))
    op.add_column('member', sa.Column('clue_request_sent_at', sa.DateTime(), nullable=True))
    op.drop_constraint(op.f('ck_message_log_kind_valid'), 'message_log', type_='check')
    op.create_check_constraint(
        op.f('ck_message_log_kind_valid'),
        'message_log',
        "kind IN ('join_confirmation', 'draw_result', 'final', "
        "'clue_request', 'clue_ack', 'clue_delivery')",
    )


def downgrade() -> None:
    op.execute("DELETE FROM message_log WHERE kind IN ('clue_request', 'clue_ack', 'clue_delivery')")
    op.drop_constraint(op.f('ck_message_log_kind_valid'), 'message_log', type_='check')
    op.create_check_constraint(
        op.f('ck_message_log_kind_valid'),
        'message_log',
        "kind IN ('join_confirmation', 'draw_result', 'final')",
    )
    op.drop_column('member', 'clue_request_sent_at')
    op.drop_column('member', 'last_inbound_at')
    op.drop_table('clue')
