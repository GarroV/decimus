-- Optional review aggregates; no core/report/methodology mutations.

CREATE TABLE oversight_runs (
 tenant_code text NOT NULL, run_id text NOT NULL,
 payload jsonb NOT NULL DEFAULT '{"sources":{},"operations":{},"proposals":{}}',
 PRIMARY KEY (tenant_code, run_id)
);
ALTER TABLE oversight_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE oversight_runs FORCE ROW LEVEL SECURITY;
CREATE POLICY oversight_tenant ON oversight_runs
 USING (tenant_code = current_setting('decimus.space', true))
 WITH CHECK (tenant_code = current_setting('decimus.space', true));

GRANT SELECT, INSERT, UPDATE ON oversight_runs TO dodo_audit_app;
CREATE TABLE dictionary_publications (
 tenant_code text NOT NULL, operation_id text NOT NULL,
 fingerprint jsonb NOT NULL, version text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_code, operation_id)
);
ALTER TABLE dictionary_publications ENABLE ROW LEVEL SECURITY;
ALTER TABLE dictionary_publications FORCE ROW LEVEL SECURITY;
CREATE POLICY dictionary_publications_tenant ON dictionary_publications
 USING (tenant_code = current_setting('decimus.space', true))
 WITH CHECK (tenant_code = current_setting('decimus.space', true));
GRANT SELECT, INSERT ON dictionary_publications TO dodo_audit_app;

-- Narrow lock capability, not UPDATE/DELETE access to the dictionary. Existing
-- app INSERT and admin UPDATE writers conflict with this transaction-held lock.
CREATE FUNCTION lock_synonym_publication() RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 LOCK TABLE public.phrase_aliases IN SHARE ROW EXCLUSIVE MODE;
$$;
REVOKE ALL ON FUNCTION lock_synonym_publication() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION lock_synonym_publication() TO dodo_audit_app;
