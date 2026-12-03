-- The mock Jira: tickets the assistant creates once a member approves.
CREATE TABLE agent.tickets (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id uuid NOT NULL,
    summary text NOT NULL,
    description text NOT NULL,
    priority text NOT NULL CHECK (priority IN ('Low', 'Medium', 'High')),
    created_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    run_id uuid NOT NULL
);
CREATE INDEX tickets_by_workspace ON agent.tickets (tenant_id, created_at DESC);
