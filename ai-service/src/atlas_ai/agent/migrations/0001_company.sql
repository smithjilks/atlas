-- Each workspace's sample business data, queried by the assistant's read-only SQL tool.
-- Row-level security is forced, so even the owning role sees only the workspace set in
-- app.tenant_id; the reader role sees nothing without it.

CREATE TABLE company.people (
    tenant_id uuid NOT NULL,
    id integer NOT NULL,
    name text NOT NULL,
    team text NOT NULL,
    role text NOT NULL,
    manager_id integer,
    location text NOT NULL,
    started_on date NOT NULL,
    PRIMARY KEY (tenant_id, id)
);
COMMENT ON TABLE company.people IS 'Everyone at the company, with their team, role and manager.';

CREATE TABLE company.leave_balances (
    tenant_id uuid NOT NULL,
    person_id integer NOT NULL,
    year integer NOT NULL,
    entitlement_days numeric(4, 1) NOT NULL,
    carried_over_days numeric(4, 1) NOT NULL,
    taken_days numeric(4, 1) NOT NULL,
    PRIMARY KEY (tenant_id, person_id, year),
    FOREIGN KEY (tenant_id, person_id) REFERENCES company.people (tenant_id, id) ON DELETE CASCADE
);
COMMENT ON TABLE company.leave_balances IS 'Annual leave per person and year: days given, carried over from last year, and taken.';

CREATE TABLE company.expenses (
    tenant_id uuid NOT NULL,
    id integer NOT NULL,
    person_id integer NOT NULL,
    spent_on date NOT NULL,
    submitted_on date NOT NULL,
    category text NOT NULL,
    amount_eur numeric(10, 2) NOT NULL,
    has_receipt boolean NOT NULL,
    status text NOT NULL CHECK (status IN ('submitted', 'approved', 'rejected')),
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, person_id) REFERENCES company.people (tenant_id, id) ON DELETE CASCADE
);
COMMENT ON TABLE company.expenses IS 'Expense claims: when the money was spent and claimed, how much, and whether a receipt is attached.';

CREATE TABLE company.incidents (
    tenant_id uuid NOT NULL,
    id integer NOT NULL,
    title text NOT NULL,
    severity text NOT NULL CHECK (severity IN ('SEV1', 'SEV2', 'SEV3')),
    opened_at timestamptz NOT NULL,
    resolved_at timestamptz,
    lead_id integer,
    review_completed_on date,
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, lead_id) REFERENCES company.people (tenant_id, id) ON DELETE SET NULL (lead_id)
);
COMMENT ON TABLE company.incidents IS 'Production incidents: severity, when they opened and were resolved, the incident lead, and when the blameless review was done.';

DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['people', 'leave_balances', 'expenses', 'incidents'] LOOP
        EXECUTE format('ALTER TABLE company.%I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE company.%I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format(
            'CREATE POLICY in_workspace ON company.%I FOR ALL '
            'USING (tenant_id = nullif(current_setting(''app.tenant_id'', true), '''')::uuid) '
            'WITH CHECK (tenant_id = nullif(current_setting(''app.tenant_id'', true), '''')::uuid)',
            t
        );
    END LOOP;
END $$;
