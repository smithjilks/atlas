-- The sections each indexed chunk came from (its "parent"): the text under one heading. Search
-- finds a chunk; answering can then read its whole section for more context.
create table sections (
    id uuid primary key,
    tenant_id uuid not null,
    document_id uuid not null,
    content_hash text not null,
    ordinal integer not null,
    heading_path text[] not null,
    content text not null,
    pages integer[] not null,
    created_at timestamptz not null default now(),
    unique (document_id, content_hash, ordinal)
);

create index sections_tenant_document on sections (tenant_id, document_id);
