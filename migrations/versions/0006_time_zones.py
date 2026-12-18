"""Catálogo global de zonas horarias IANA (spec 010).

Revision ID: 0006
Revises: 0005

Identidad estable, nombres IANA, clasificación, alias resueltos directamente (sin cadenas),
asociaciones país-zona y localizaciones opcionales. Sin offsets ni DST: pertenecen al motor
temporal. Depende de `reference.locale*` y `reference.country*` (no al revés).
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

TABLES = (
    "reference.timezone_snapshot, reference.timezone, reference.timezone_alias, "
    "reference.country_timezone, reference.timezone_locale"
)

UPGRADE = r"""
CREATE TABLE reference.timezone_snapshot (
    snapshot_version bigint NOT NULL,
    content_digest text NOT NULL,
    locale_snapshot_version bigint NOT NULL,
    country_snapshot_version bigint NOT NULL,
    tzdb_version text NOT NULL,
    tzdb_profile text NOT NULL,
    tzdb_files jsonb NOT NULL,
    provenance jsonb NOT NULL,
    artifact jsonb NOT NULL,
    incorporated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT timezone_snapshot_pkey PRIMARY KEY (snapshot_version),
    CONSTRAINT timezone_snapshot_version_positive CHECK (snapshot_version > 0),
    CONSTRAINT timezone_snapshot_tzdb_fields
        CHECK (tzdb_version <> '' AND tzdb_profile <> ''
               AND jsonb_typeof(tzdb_files) = 'array'),
    CONSTRAINT timezone_snapshot_locale_snapshot_fk FOREIGN KEY (locale_snapshot_version)
        REFERENCES reference.locale_snapshot (snapshot_version),
    CONSTRAINT timezone_snapshot_country_snapshot_fk FOREIGN KEY (country_snapshot_version)
        REFERENCES reference.country_snapshot (snapshot_version)
);

CREATE TABLE reference.timezone (
    timezone_id uuid NOT NULL,
    iana_name text NOT NULL,
    kind text NOT NULL,
    status text NOT NULL,
    first_snapshot_version bigint NOT NULL,
    last_changed_snapshot_version bigint NOT NULL,
    CONSTRAINT timezone_pkey PRIMARY KEY (timezone_id),
    CONSTRAINT timezone_iana_name_format
        CHECK (iana_name ~ '^[A-Za-z0-9_+\-]+(/[A-Za-z0-9_+\-]+)*$'),
    CONSTRAINT timezone_kind_valid CHECK (kind IN ('geographic', 'fixed_offset')),
    CONSTRAINT timezone_status_valid CHECK (status IN ('active', 'inactive')),
    CONSTRAINT timezone_first_snapshot_fk FOREIGN KEY (first_snapshot_version)
        REFERENCES reference.timezone_snapshot (snapshot_version),
    CONSTRAINT timezone_last_changed_snapshot_fk FOREIGN KEY (last_changed_snapshot_version)
        REFERENCES reference.timezone_snapshot (snapshot_version)
);

CREATE UNIQUE INDEX timezone_iana_name_ci_key ON reference.timezone (lower(iana_name));

CREATE TABLE reference.timezone_alias (
    alias text NOT NULL,
    timezone_id uuid NOT NULL,
    first_snapshot_version bigint NOT NULL,
    CONSTRAINT timezone_alias_pkey PRIMARY KEY (alias),
    CONSTRAINT timezone_alias_format
        CHECK (alias ~ '^[A-Za-z0-9_+\-]+(/[A-Za-z0-9_+\-]+)*$'),
    CONSTRAINT timezone_alias_timezone_fk FOREIGN KEY (timezone_id)
        REFERENCES reference.timezone (timezone_id),
    CONSTRAINT timezone_alias_first_snapshot_fk FOREIGN KEY (first_snapshot_version)
        REFERENCES reference.timezone_snapshot (snapshot_version)
);

CREATE UNIQUE INDEX timezone_alias_ci_key ON reference.timezone_alias (lower(alias));

CREATE TABLE reference.country_timezone (
    country_id uuid NOT NULL,
    timezone_id uuid NOT NULL,
    source text NOT NULL,
    CONSTRAINT country_timezone_pkey PRIMARY KEY (country_id, timezone_id),
    CONSTRAINT country_timezone_source_trimmed
        CHECK (source <> '' AND source = btrim(source)),
    CONSTRAINT country_timezone_country_fk FOREIGN KEY (country_id)
        REFERENCES reference.country (country_id),
    CONSTRAINT country_timezone_timezone_fk FOREIGN KEY (timezone_id)
        REFERENCES reference.timezone (timezone_id)
);

CREATE INDEX country_timezone_timezone_idx ON reference.country_timezone (timezone_id);

CREATE TABLE reference.timezone_locale (
    timezone_id uuid NOT NULL,
    locale_id uuid NOT NULL,
    label text NOT NULL,
    search_terms text[] NOT NULL DEFAULT '{}',
    source text NOT NULL,
    CONSTRAINT timezone_locale_pkey PRIMARY KEY (timezone_id, locale_id),
    CONSTRAINT timezone_locale_label_trimmed
        CHECK (label <> '' AND label = btrim(label)),
    CONSTRAINT timezone_locale_terms_no_nulls
        CHECK (array_position(search_terms, NULL) IS NULL),
    CONSTRAINT timezone_locale_source_trimmed
        CHECK (source <> '' AND source = btrim(source)),
    CONSTRAINT timezone_locale_timezone_fk FOREIGN KEY (timezone_id)
        REFERENCES reference.timezone (timezone_id),
    CONSTRAINT timezone_locale_locale_fk FOREIGN KEY (locale_id)
        REFERENCES reference.locale (locale_id)
);

-- Historia y alias: inmutables (no se borran ni se reasignan).
CREATE FUNCTION reference.tz_reject_history_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'reference.% is immutable', TG_TABLE_NAME
        USING ERRCODE = 'restrict_violation';
END
$$;

-- Las zonas publicadas nunca se borran; solo cambian status y nombre IANA con alias de respaldo.
CREATE FUNCTION reference.tz_reject_zone_delete() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'published rows of reference.% are never deleted', TG_TABLE_NAME
        USING ERRCODE = 'restrict_violation';
END
$$;

CREATE FUNCTION reference.tz_reject_identity_change() RETURNS trigger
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

-- El nombre canónico y los alias son espacios de nombres disjuntos (sin distinguir mayúsculas).
CREATE FUNCTION reference.tz_check_canonical_name_disjoint() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM reference.timezone_alias a WHERE lower(a.alias) = lower(NEW.iana_name)
    ) THEN
        RAISE EXCEPTION 'canonical IANA name % collides with a published alias', NEW.iana_name
            USING ERRCODE = 'unique_violation', CONSTRAINT = 'timezone_canonical_alias_disjoint';
    END IF;
    RETURN NEW;
END
$$;

CREATE FUNCTION reference.tz_check_alias_disjoint() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM reference.timezone t WHERE lower(t.iana_name) = lower(NEW.alias)
    ) THEN
        RAISE EXCEPTION 'alias % collides with a canonical IANA name', NEW.alias
            USING ERRCODE = 'unique_violation', CONSTRAINT = 'timezone_canonical_alias_disjoint';
    END IF;
    RETURN NEW;
END
$$;

-- RF-5: si cambia el nombre canónico, al commit debe existir un alias con el nombre anterior
-- apuntando al mismo timezone_id. Diferido para permitir actualizar zona e insertar alias en la
-- misma transacción (incorporación).
CREATE FUNCTION reference.tz_check_rename_requires_alias() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.iana_name IS NOT DISTINCT FROM NEW.iana_name THEN
        RETURN NULL;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM reference.timezone_alias a
        WHERE a.timezone_id = NEW.timezone_id AND a.alias = OLD.iana_name
    ) THEN
        RAISE EXCEPTION 'renaming a timezone requires an alias with the previous IANA name %',
            OLD.iana_name
            USING ERRCODE = 'check_violation', CONSTRAINT = 'timezone_rename_requires_alias';
    END IF;
    RETURN NULL;
END
$$;

CREATE TRIGGER timezone_snapshot_immutable
    BEFORE UPDATE OR DELETE ON reference.timezone_snapshot
    FOR EACH ROW EXECUTE FUNCTION reference.tz_reject_history_change();
CREATE TRIGGER timezone_snapshot_no_truncate
    BEFORE TRUNCATE ON reference.timezone_snapshot
    FOR EACH STATEMENT EXECUTE FUNCTION reference.tz_reject_history_change();

CREATE TRIGGER timezone_no_delete
    BEFORE DELETE ON reference.timezone
    FOR EACH ROW EXECUTE FUNCTION reference.tz_reject_zone_delete();
CREATE TRIGGER timezone_no_truncate
    BEFORE TRUNCATE ON reference.timezone
    FOR EACH STATEMENT EXECUTE FUNCTION reference.tz_reject_zone_delete();
CREATE TRIGGER timezone_identity_immutable
    BEFORE UPDATE ON reference.timezone
    FOR EACH ROW EXECUTE FUNCTION
        reference.tz_reject_identity_change('timezone_id', 'kind', 'first_snapshot_version');
CREATE TRIGGER timezone_canonical_name_disjoint
    BEFORE INSERT OR UPDATE OF iana_name ON reference.timezone
    FOR EACH ROW EXECUTE FUNCTION reference.tz_check_canonical_name_disjoint();
CREATE CONSTRAINT TRIGGER timezone_rename_requires_alias
    AFTER UPDATE OF iana_name ON reference.timezone
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION reference.tz_check_rename_requires_alias();

CREATE TRIGGER timezone_alias_immutable
    BEFORE UPDATE OR DELETE ON reference.timezone_alias
    FOR EACH ROW EXECUTE FUNCTION reference.tz_reject_history_change();
CREATE TRIGGER timezone_alias_no_truncate
    BEFORE TRUNCATE ON reference.timezone_alias
    FOR EACH STATEMENT EXECUTE FUNCTION reference.tz_reject_history_change();
CREATE TRIGGER timezone_alias_disjoint
    BEFORE INSERT OR UPDATE ON reference.timezone_alias
    FOR EACH ROW EXECUTE FUNCTION reference.tz_check_alias_disjoint();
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
        GRANT SELECT, INSERT ON reference.timezone_snapshot, reference.timezone TO reference_loader;
        GRANT SELECT, INSERT ON reference.timezone_alias TO reference_loader;
        GRANT SELECT, INSERT, DELETE ON reference.country_timezone, reference.timezone_locale
            TO reference_loader;
        GRANT UPDATE (iana_name, status, last_changed_snapshot_version)
            ON reference.timezone TO reference_loader;
    END IF;
END
$$;
"""

DOWNGRADE = """
DROP TABLE reference.timezone_locale;
DROP TABLE reference.country_timezone;
DROP TABLE reference.timezone_alias;
DROP TABLE reference.timezone;
DROP TABLE reference.timezone_snapshot;
DROP FUNCTION reference.tz_check_alias_disjoint();
DROP FUNCTION reference.tz_check_rename_requires_alias();
DROP FUNCTION reference.tz_check_canonical_name_disjoint();
DROP FUNCTION reference.tz_reject_identity_change();
DROP FUNCTION reference.tz_reject_zone_delete();
DROP FUNCTION reference.tz_reject_history_change();
"""


def upgrade() -> None:
    op.execute(UPGRADE)
    op.execute(GRANTS)


def downgrade() -> None:
    op.execute(DOWNGRADE)
