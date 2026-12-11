# Route prefix is resolved via routing.json, then effective station registry or historical mappings.
def reservation_key(tenant_id, station, plan_date): return tenant_id, station, plan_date
