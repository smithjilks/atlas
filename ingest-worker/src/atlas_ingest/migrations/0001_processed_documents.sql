-- One row per document version the worker has finished with, keyed by document id and content
-- hash. Kafka may deliver an event more than once; the worker checks here first and skips work
-- it has already done.
create table processed_documents (
    document_id uuid not null,
    content_hash text not null,
    tenant_id uuid not null,
    event_id text,
    outcome text not null check (outcome in ('PARSED', 'FAILED')),
    parsed_key text,
    failure_reason text,
    processed_at timestamptz not null default now(),
    primary key (document_id, content_hash)
);
