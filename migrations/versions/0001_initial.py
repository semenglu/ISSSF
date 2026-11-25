"""Initial schema, fixed SQL snapshot for reproducible PostgreSQL setup."""
from pathlib import Path
from alembic import op

revision='0001'
down_revision=None


def upgrade():
    if op.get_bind().dialect.name!='postgresql':
        raise RuntimeError('Эта миграция предназначена для PostgreSQL')
    sql=(Path(__file__).resolve().parents[2]/'sql'/'schema.sql').read_text(encoding='utf-8')
    op.execute(sql)


def downgrade():
    for name in ('agent_citations','agent_requests','audit_events','record_versions','materials','schedule_entries','subjects','study_groups','rooms','teachers','departments','sources','sessions','user_scopes','users','roles'):
        op.drop_table(name)
