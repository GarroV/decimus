-- Operational important-check gate. No inspection or checklist is changed.
alter table service_settings drop constraint service_settings_key_check;
alter table service_settings add constraint service_settings_key_check
    check (key in ('action_plans_enabled', 'home_attention_units', 'technical_completion_required'));
