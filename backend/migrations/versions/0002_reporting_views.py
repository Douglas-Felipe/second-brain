"""Visões que o Grafana pode ler. Nenhuma tem texto do diário."""

from alembic import op

revision = "0002"
down_revision = "0001"

STATEMENTS = """
CREATE SCHEMA reporting;

CREATE VIEW reporting.llm_usage AS
    SELECT id, created_at, operation, model, input_tokens, output_tokens, cached_tokens,
           cost_usd, budget_usd, duration_ms, outcome, trace_id
    FROM public.llm_usage;

CREATE VIEW reporting.entry_status AS
    SELECT id, status, attempts, created_at FROM public.entries;

CREATE VIEW reporting.answers AS
    SELECT id, created_at, first_token_ms, total_ms, trace_id,
           cardinality(source_entry_ids) AS source_count
    FROM public.messages
    WHERE role = 'assistant';

CREATE VIEW reporting.database_size AS
    SELECT pg_database_size(current_database()) AS bytes;
"""


def upgrade() -> None:
    op.execute(STATEMENTS)


def downgrade() -> None:
    raise NotImplementedError("restaure uma cópia de segurança em vez de desfazer a migração")
