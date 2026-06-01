-- Row Level Security: tenant isolation enforced at DB layer (not app-code WHERE)
-- Session variable app.current_property_id must be set before tenant queries.

ALTER TABLE properties ENABLE ROW LEVEL SECURITY;
ALTER TABLE rooms ENABLE ROW LEVEL SECURITY;
ALTER TABLE rates ENABLE ROW LEVEL SECURITY;
ALTER TABLE bookings ENABLE ROW LEVEL SECURITY;
ALTER TABLE property_config ENABLE ROW LEVEL SECURITY;
ALTER TABLE processed_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE events ENABLE ROW LEVEL SECURITY;
-- queue_jobs + classify_metrics: internal ops tables, no RLS

ALTER TABLE properties FORCE ROW LEVEL SECURITY;
ALTER TABLE rooms FORCE ROW LEVEL SECURITY;
ALTER TABLE rates FORCE ROW LEVEL SECURITY;
ALTER TABLE bookings FORCE ROW LEVEL SECURITY;
ALTER TABLE property_config FORCE ROW LEVEL SECURITY;
ALTER TABLE processed_messages FORCE ROW LEVEL SECURITY;
ALTER TABLE events FORCE ROW LEVEL SECURITY;

CREATE OR REPLACE FUNCTION current_property_id() RETURNS TEXT AS $$
  SELECT NULLIF(current_setting('app.current_property_id', true), '');
$$ LANGUAGE sql STABLE;

CREATE OR REPLACE FUNCTION is_admin_session() RETURNS BOOLEAN AS $$
  SELECT COALESCE(current_setting('app.is_admin', true), '') = 'true';
$$ LANGUAGE sql STABLE;

-- Tenant isolation: visible only when session matches property OR admin bootstrap
CREATE POLICY tenant_properties ON properties
  FOR ALL USING (property_id = current_property_id() OR is_admin_session())
  WITH CHECK (property_id = current_property_id() OR is_admin_session());

CREATE POLICY tenant_rooms ON rooms
  FOR ALL USING (property_id = current_property_id() OR is_admin_session())
  WITH CHECK (property_id = current_property_id() OR is_admin_session());

CREATE POLICY tenant_rates ON rates
  FOR ALL USING (property_id = current_property_id() OR is_admin_session())
  WITH CHECK (property_id = current_property_id() OR is_admin_session());

CREATE POLICY tenant_bookings ON bookings
  FOR ALL USING (property_id = current_property_id() OR is_admin_session())
  WITH CHECK (property_id = current_property_id() OR is_admin_session());

CREATE POLICY tenant_property_config ON property_config
  FOR ALL USING (property_id = current_property_id() OR is_admin_session())
  WITH CHECK (property_id = current_property_id() OR is_admin_session());

CREATE POLICY tenant_processed_messages ON processed_messages
  FOR ALL USING (property_id = current_property_id() OR is_admin_session())
  WITH CHECK (property_id = current_property_id() OR is_admin_session());

CREATE POLICY tenant_events ON events
  FOR ALL USING (property_id = current_property_id() OR is_admin_session())
  WITH CHECK (property_id = current_property_id() OR is_admin_session());
