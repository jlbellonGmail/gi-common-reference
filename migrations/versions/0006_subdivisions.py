"""Catálogo global de Administrative Subdivisions (spec 009, REFE-08).

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

TABLES = (
    "reference.subdivision_snapshot, reference.subdivision, reference.subdivision_locale, "
    "reference.subdivision_alias, reference.subdivision_coverage, reference.subdivision_recoding"
)

UPGRADE = r"""
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE reference.subdivision_snapshot (
    snapshot_version bigint NOT NULL,
    content_digest text NOT NULL,
    locale_snapshot_version bigint NOT NULL,
    country_snapshot_version bigint NOT NULL,
    country_current_snapshot_version bigint NOT NULL,
    required_locales_version integer NOT NULL,
    selection_profile_version integer NOT NULL,
    provenance jsonb NOT NULL,
    artifact jsonb NOT NULL,
    incorporated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT subdivision_snapshot_pkey PRIMARY KEY (snapshot_version),
    CONSTRAINT subdivision_snapshot_version_positive CHECK (snapshot_version > 0),
    CONSTRAINT subdivision_snapshot_required_locales_version_positive
        CHECK (required_locales_version > 0),
    CONSTRAINT subdivision_snapshot_selection_profile_version_positive
        CHECK (selection_profile_version > 0),
    CONSTRAINT subdivision_snapshot_country_versions_ordered
        CHECK (country_current_snapshot_version >= country_snapshot_version),
    CONSTRAINT subdivision_snapshot_locale_snapshot_fk FOREIGN KEY (locale_snapshot_version)
        REFERENCES reference.locale_snapshot (snapshot_version),
    CONSTRAINT subdivision_snapshot_country_declared_fk FOREIGN KEY (country_snapshot_version)
        REFERENCES reference.country_snapshot (snapshot_version),
    CONSTRAINT subdivision_snapshot_country_current_fk
        FOREIGN KEY (country_current_snapshot_version)
        REFERENCES reference.country_snapshot (snapshot_version)
);

-- Sin textos dependientes del idioma en `subdivision`: los nombres viven en subdivision_locale.
CREATE TABLE reference.subdivision (
    subdivision_id uuid NOT NULL,
    country_id uuid NOT NULL,
    iso_code text NOT NULL,
    category text NOT NULL,
    status text NOT NULL,
    valid_from date NOT NULL,
    valid_to date,
    successor_subdivision_ids uuid[] NOT NULL DEFAULT '{}',
    -- Índice de búsqueda denormalizado, mantenido por la incorporación (nunca es API pública):
    -- términos normalizados empaquetados con chr(31) para filtrar sin unnest/joins y mapa
    -- locale_id -> nombre normalizado para desempatar por el locale efectivo.
    names_text text NOT NULL DEFAULT '',
    aliases_text text NOT NULL DEFAULT '',
    sort_names jsonb NOT NULL DEFAULT '{}'::jsonb,
    first_snapshot_version bigint NOT NULL,
    codes_snapshot_version bigint NOT NULL,
    last_changed_snapshot_version bigint NOT NULL,
    CONSTRAINT subdivision_pkey PRIMARY KEY (subdivision_id),
    CONSTRAINT subdivision_iso_code_format CHECK (iso_code ~ '^[A-Z]{2}-[A-Z0-9]{1,3}$'),
    -- La categoría es política versionada (perfil de selección): la base protege forma;
    -- el dominio valida pertenencia al perfil del país.
    CONSTRAINT subdivision_category_trimmed
        CHECK (category <> '' AND category !~ '^\s' AND category !~ '\s$'),
    CONSTRAINT subdivision_status_valid CHECK (status IN ('active', 'inactive')),
    CONSTRAINT subdivision_validity_consistent CHECK (
        (status = 'active' AND valid_to IS NULL)
        OR (status = 'inactive' AND valid_to IS NOT NULL)),
    CONSTRAINT subdivision_validity_ordered CHECK (valid_to IS NULL OR valid_to > valid_from),
    CONSTRAINT subdivision_successor_no_nulls
        CHECK (array_position(successor_subdivision_ids, NULL) IS NULL),
    CONSTRAINT subdivision_successor_ascending_unique
        CHECK (reference.is_strictly_ascending(successor_subdivision_ids)),
    CONSTRAINT subdivision_successor_not_self
        CHECK (NOT (subdivision_id = ANY (successor_subdivision_ids))),
    CONSTRAINT subdivision_successor_requires_inactive
        CHECK (cardinality(successor_subdivision_ids) = 0 OR status = 'inactive'),
    CONSTRAINT subdivision_iso_code_active_unique EXCLUDE USING btree (iso_code WITH =)
        WHERE (status = 'active') DEFERRABLE INITIALLY DEFERRED,
    CONSTRAINT subdivision_iso_code_period_exclude EXCLUDE USING gist (
        iso_code WITH =,
        daterange(valid_from, COALESCE(valid_to, 'infinity'::date), '[)') WITH &&
    ) DEFERRABLE INITIALLY DEFERRED,
    CONSTRAINT subdivision_country_fk FOREIGN KEY (country_id)
        REFERENCES reference.country (country_id),
    CONSTRAINT subdivision_first_snapshot_fk FOREIGN KEY (first_snapshot_version)
        REFERENCES reference.subdivision_snapshot (snapshot_version),
    CONSTRAINT subdivision_codes_snapshot_fk FOREIGN KEY (codes_snapshot_version)
        REFERENCES reference.subdivision_snapshot (snapshot_version),
    CONSTRAINT subdivision_last_changed_snapshot_fk FOREIGN KEY (last_changed_snapshot_version)
        REFERENCES reference.subdivision_snapshot (snapshot_version)
);

CREATE TABLE reference.subdivision_locale (
    subdivision_id uuid NOT NULL,
    locale_id uuid NOT NULL,
    name text NOT NULL,
    name_normalized text NOT NULL,
    CONSTRAINT subdivision_locale_pkey PRIMARY KEY (subdivision_id, locale_id),
    CONSTRAINT subdivision_locale_name_trimmed
        CHECK (name <> '' AND name !~ '^\s' AND name !~ '\s$'),
    CONSTRAINT subdivision_locale_name_normalized_valid
        CHECK (name_normalized <> '' AND name_normalized !~ '^\s' AND name_normalized !~ '\s$'),
    CONSTRAINT subdivision_locale_subdivision_fk FOREIGN KEY (subdivision_id)
        REFERENCES reference.subdivision (subdivision_id),
    CONSTRAINT subdivision_locale_locale_fk FOREIGN KEY (locale_id)
        REFERENCES reference.locale (locale_id)
);

CREATE TABLE reference.subdivision_alias (
    subdivision_id uuid NOT NULL,
    locale_id uuid NOT NULL,
    normalized_alias text NOT NULL,
    alias text NOT NULL,
    CONSTRAINT subdivision_alias_pkey PRIMARY KEY (subdivision_id, locale_id, normalized_alias),
    CONSTRAINT subdivision_alias_trimmed
        CHECK (alias <> '' AND alias !~ '^\s' AND alias !~ '\s$'),
    CONSTRAINT subdivision_alias_normalized_valid
        CHECK (normalized_alias <> '' AND normalized_alias !~ '^\s' AND normalized_alias !~ '\s$'),
    CONSTRAINT subdivision_alias_subdivision_fk FOREIGN KEY (subdivision_id)
        REFERENCES reference.subdivision (subdivision_id),
    CONSTRAINT subdivision_alias_locale_fk FOREIGN KEY (locale_id)
        REFERENCES reference.locale (locale_id)
);

CREATE TABLE reference.subdivision_coverage (
    snapshot_version bigint NOT NULL,
    country_id uuid NOT NULL,
    status text NOT NULL,
    justification text NOT NULL,
    CONSTRAINT subdivision_coverage_pkey PRIMARY KEY (snapshot_version, country_id),
    CONSTRAINT subdivision_coverage_status_valid
        CHECK (status IN ('pending', 'complete', 'not_applicable')),
    CONSTRAINT subdivision_coverage_justification_trimmed
        CHECK (justification <> '' AND justification !~ '^\s' AND justification !~ '\s$'),
    CONSTRAINT subdivision_coverage_snapshot_fk FOREIGN KEY (snapshot_version)
        REFERENCES reference.subdivision_snapshot (snapshot_version),
    CONSTRAINT subdivision_coverage_country_fk FOREIGN KEY (country_id)
        REFERENCES reference.country (country_id)
);

CREATE TABLE reference.subdivision_recoding (
    subdivision_id uuid NOT NULL,
    snapshot_version bigint NOT NULL,
    previous_iso_code text NOT NULL,
    new_iso_code text NOT NULL,
    provenance jsonb NOT NULL,
    CONSTRAINT subdivision_recoding_pkey PRIMARY KEY (subdivision_id, snapshot_version),
    CONSTRAINT subdivision_recoding_code_format CHECK (
        previous_iso_code ~ '^[A-Z]{2}-[A-Z0-9]{1,3}$'
        AND new_iso_code ~ '^[A-Z]{2}-[A-Z0-9]{1,3}$'),
    CONSTRAINT subdivision_recoding_changes_code
        CHECK (previous_iso_code IS DISTINCT FROM new_iso_code),
    CONSTRAINT subdivision_recoding_subdivision_fk FOREIGN KEY (subdivision_id)
        REFERENCES reference.subdivision (subdivision_id),
    CONSTRAINT subdivision_recoding_snapshot_fk FOREIGN KEY (snapshot_version)
        REFERENCES reference.subdivision_snapshot (snapshot_version)
);

CREATE FUNCTION reference.reject_subdivision_history_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'reference.% is immutable', TG_TABLE_NAME
        USING ERRCODE = 'restrict_violation';
END
$$;

CREATE FUNCTION reference.reject_subdivision_catalog_delete() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'published rows of reference.% are never deleted', TG_TABLE_NAME
        USING ERRCODE = 'restrict_violation';
END
$$;

CREATE FUNCTION reference.reject_subdivision_identity_change() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    identity_column text;
BEGIN
    FOREACH identity_column IN ARRAY TG_ARGV LOOP
        IF to_jsonb(NEW) -> identity_column IS DISTINCT FROM to_jsonb(OLD) -> identity_column THEN
            RAISE EXCEPTION 'reference.%.% is immutable once published',
                TG_TABLE_NAME, identity_column
                USING ERRCODE = 'restrict_violation';
        END IF;
    END LOOP;
    RETURN NEW;
END
$$;

CREATE FUNCTION reference.check_subdivision_codes_snapshot_coupled() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    code_changed boolean := NEW.iso_code IS DISTINCT FROM OLD.iso_code;
    version_changed boolean :=
        NEW.codes_snapshot_version IS DISTINCT FROM OLD.codes_snapshot_version;
BEGIN
    IF code_changed <> version_changed THEN
        RAISE EXCEPTION
            'reference.subdivision.codes_snapshot_version must change with iso_code'
            USING ERRCODE = 'restrict_violation',
                  CONSTRAINT = 'subdivision_codes_snapshot_coupled';
    END IF;
    RETURN NEW;
END
$$;

CREATE FUNCTION reference.check_subdivision_codes_require_recoding() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM reference.subdivision_recoding r
        WHERE r.subdivision_id = NEW.subdivision_id
          AND r.snapshot_version = NEW.codes_snapshot_version
          AND r.previous_iso_code = OLD.iso_code
          AND r.new_iso_code = NEW.iso_code
    ) THEN
        RAISE EXCEPTION
            'a subdivision code change needs its recoding trace in the same snapshot'
            USING ERRCODE = 'restrict_violation',
                  CONSTRAINT = 'subdivision_codes_require_recoding';
    END IF;
    RETURN NULL;
END
$$;

CREATE FUNCTION reference.check_subdivision_successors_exist() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM unnest(NEW.successor_subdivision_ids) AS r(successor_id)
        WHERE NOT EXISTS (
            SELECT 1 FROM reference.subdivision s WHERE s.subdivision_id = r.successor_id
        )
    ) THEN
        RAISE EXCEPTION 'a successor of reference.subdivision does not exist'
            USING ERRCODE = 'check_violation', CONSTRAINT = 'subdivision_successor_exists';
    END IF;
    RETURN NULL;
END
$$;

CREATE FUNCTION reference.check_subdivision_country_code() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    alpha2_value text;
BEGIN
    SELECT alpha2 INTO alpha2_value FROM reference.country
    WHERE country_id = NEW.country_id;
    IF alpha2_value IS NULL OR left(NEW.iso_code, 2) <> alpha2_value THEN
        RAISE EXCEPTION 'reference.subdivision.iso_code must start with the country alpha2'
            USING ERRCODE = 'check_violation',
                  CONSTRAINT = 'subdivision_country_code_coherence';
    END IF;
    RETURN NULL;
END
$$;

CREATE FUNCTION reference.check_subdivision_successor_cycles() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (
        WITH RECURSIVE walk(successor_id, path) AS (
            SELECT successor_id,
                   ARRAY[NEW.subdivision_id, successor_id]::uuid[]
            FROM unnest(NEW.successor_subdivision_ids) AS first(successor_id)
            UNION ALL
            SELECT nxt.successor_id, walk.path || nxt.successor_id
            FROM walk
            JOIN reference.subdivision current
              ON current.subdivision_id = walk.successor_id
            CROSS JOIN LATERAL unnest(current.successor_subdivision_ids) AS nxt(successor_id)
            WHERE NOT (nxt.successor_id = ANY (
                walk.path[2:cardinality(walk.path) - 1]))
        )
        SELECT 1 FROM walk WHERE successor_id = NEW.subdivision_id
    ) THEN
        RAISE EXCEPTION 'a subdivision successor cycle is not allowed'
            USING ERRCODE = 'check_violation',
                  CONSTRAINT = 'subdivision_successor_cycle';
    END IF;
    RETURN NULL;
END
$$;

CREATE TRIGGER subdivision_snapshot_immutable
    BEFORE UPDATE OR DELETE ON reference.subdivision_snapshot
    FOR EACH ROW EXECUTE FUNCTION reference.reject_subdivision_history_change();
CREATE TRIGGER subdivision_snapshot_no_truncate
    BEFORE TRUNCATE ON reference.subdivision_snapshot
    FOR EACH STATEMENT EXECUTE FUNCTION reference.reject_subdivision_history_change();

CREATE TRIGGER subdivision_coverage_immutable
    BEFORE UPDATE OR DELETE ON reference.subdivision_coverage
    FOR EACH ROW EXECUTE FUNCTION reference.reject_subdivision_history_change();
CREATE TRIGGER subdivision_coverage_no_truncate
    BEFORE TRUNCATE ON reference.subdivision_coverage
    FOR EACH STATEMENT EXECUTE FUNCTION reference.reject_subdivision_history_change();

CREATE TRIGGER subdivision_recoding_immutable
    BEFORE UPDATE OR DELETE ON reference.subdivision_recoding
    FOR EACH ROW EXECUTE FUNCTION reference.reject_subdivision_history_change();
CREATE TRIGGER subdivision_recoding_no_truncate
    BEFORE TRUNCATE ON reference.subdivision_recoding
    FOR EACH STATEMENT EXECUTE FUNCTION reference.reject_subdivision_history_change();

CREATE TRIGGER subdivision_no_delete
    BEFORE DELETE ON reference.subdivision
    FOR EACH ROW EXECUTE FUNCTION reference.reject_subdivision_catalog_delete();
CREATE TRIGGER subdivision_no_truncate
    BEFORE TRUNCATE ON reference.subdivision
    FOR EACH STATEMENT EXECUTE FUNCTION reference.reject_subdivision_catalog_delete();
CREATE TRIGGER subdivision_identity_immutable
    BEFORE UPDATE ON reference.subdivision
    FOR EACH ROW EXECUTE FUNCTION
        reference.reject_subdivision_identity_change(
            'subdivision_id', 'country_id', 'first_snapshot_version');
CREATE TRIGGER subdivision_codes_snapshot_coupled
    BEFORE UPDATE ON reference.subdivision
    FOR EACH ROW EXECUTE FUNCTION reference.check_subdivision_codes_snapshot_coupled();
CREATE CONSTRAINT TRIGGER subdivision_codes_require_recoding
    AFTER UPDATE ON reference.subdivision DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW
    WHEN (OLD.iso_code IS DISTINCT FROM NEW.iso_code)
    EXECUTE FUNCTION reference.check_subdivision_codes_require_recoding();
CREATE CONSTRAINT TRIGGER subdivision_successor_exists
    AFTER INSERT OR UPDATE OF successor_subdivision_ids ON reference.subdivision
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION reference.check_subdivision_successors_exist();
CREATE CONSTRAINT TRIGGER subdivision_successor_cycles
    AFTER INSERT OR UPDATE OF successor_subdivision_ids ON reference.subdivision
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION reference.check_subdivision_successor_cycles();
CREATE CONSTRAINT TRIGGER subdivision_country_code_coherence
    AFTER INSERT OR UPDATE OF iso_code, country_id ON reference.subdivision
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION reference.check_subdivision_country_code();

CREATE TRIGGER subdivision_locale_no_delete
    BEFORE DELETE ON reference.subdivision_locale
    FOR EACH ROW EXECUTE FUNCTION reference.reject_subdivision_catalog_delete();
CREATE TRIGGER subdivision_locale_no_truncate
    BEFORE TRUNCATE ON reference.subdivision_locale
    FOR EACH STATEMENT EXECUTE FUNCTION reference.reject_subdivision_catalog_delete();
CREATE TRIGGER subdivision_locale_identity_immutable
    BEFORE UPDATE ON reference.subdivision_locale
    FOR EACH ROW EXECUTE FUNCTION
        reference.reject_subdivision_identity_change('subdivision_id', 'locale_id');

CREATE TRIGGER subdivision_alias_no_delete
    BEFORE DELETE ON reference.subdivision_alias
    FOR EACH ROW EXECUTE FUNCTION reference.reject_subdivision_catalog_delete();
CREATE TRIGGER subdivision_alias_no_truncate
    BEFORE TRUNCATE ON reference.subdivision_alias
    FOR EACH STATEMENT EXECUTE FUNCTION reference.reject_subdivision_catalog_delete();
CREATE TRIGGER subdivision_alias_identity_immutable
    BEFORE UPDATE ON reference.subdivision_alias
    FOR EACH ROW EXECUTE FUNCTION
        reference.reject_subdivision_identity_change(
            'subdivision_id', 'locale_id', 'normalized_alias');
"""

GRANTS = f"""
REVOKE ALL ON ALL TABLES IN SCHEMA reference FROM PUBLIC;

DO $$
DECLARE
    api_role text;
BEGIN
    FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = api_role) THEN
            EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA reference FROM %I', api_role);
        END IF;
    END LOOP;

    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'reference_reader') THEN
        GRANT SELECT ON {TABLES} TO reference_reader;
    END IF;

    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'reference_loader') THEN
        GRANT SELECT, INSERT ON {TABLES} TO reference_loader;
        GRANT UPDATE (iso_code, category, status, valid_from, valid_to,
                      successor_subdivision_ids, names_text, aliases_text, sort_names,
                      codes_snapshot_version, last_changed_snapshot_version)
            ON reference.subdivision TO reference_loader;
        GRANT UPDATE (name, name_normalized) ON reference.subdivision_locale TO reference_loader;
        GRANT UPDATE (alias) ON reference.subdivision_alias TO reference_loader;
    END IF;
END
$$;
"""

DOWNGRADE = """
DROP TABLE reference.subdivision_recoding;
DROP TABLE reference.subdivision_coverage;
DROP TABLE reference.subdivision_alias;
DROP TABLE reference.subdivision_locale;
DROP TABLE reference.subdivision;
DROP TABLE reference.subdivision_snapshot;
DROP FUNCTION reference.check_subdivision_country_code();
DROP FUNCTION reference.check_subdivision_successor_cycles();
DROP FUNCTION reference.check_subdivision_successors_exist();
DROP FUNCTION reference.check_subdivision_codes_require_recoding();
DROP FUNCTION reference.check_subdivision_codes_snapshot_coupled();
DROP FUNCTION reference.reject_subdivision_identity_change();
DROP FUNCTION reference.reject_subdivision_catalog_delete();
DROP FUNCTION reference.reject_subdivision_history_change();
"""


def upgrade() -> None:
    op.execute(UPGRADE)
    op.execute(GRANTS)


def downgrade() -> None:
    op.execute(DOWNGRADE)
