# Инвентарь кода

> Генерируется `make map`, руками не править: таблицы ниже собираются из кода
> (`tools/gen_map.py`), а `tests/test_docs_map.py` краснеет, если они отстали. Где
> лежит файл и что в нём — [`00-map.md`](00-map.md).
>
> Откуда что берётся. **Маршруты** — из `url_map` настоящих приложений: фабрики
> `create_app` и `create_walk_app` вызываются на чистом окружении с заглушками
> адресов (поэтому маршруты OAuth присутствуют: они включаются, когда заданы
> публичные адреса). **Инструменты MCP** — из объекта `TOOLS` каталога.
> **Переменные окружения** — статический разбор AST: чтение `os.environ`/`getenv`,
> чтение из словаря окружения по имени и константы вида `*_VAR`; чтение с динамически
> собранным именем сюда не попадёт. **Таблицы** — из `create table` в миграциях;
> созданные иначе (динамическим SQL) и переименованные позже здесь не отслеживаются. **Цели
> Makefile** — описание после `##` в строке цели, а без него — комментарий над ней.

## Маршруты веба

<!-- map:begin routes -->
**Админка (`src/web/app.py: create_app`)** — 274 маршрутов

| Путь | Методы | Endpoint | Файл |
|---|---|---|---|
| `/` | GET | `home` | `src/web/app.py` |
| `/.well-known/oauth-authorization-server` | GET | `oauth_metadata` | `src/web/oauth.py` |
| `/actions` | GET | `actions` | `src/web/actions_screen.py` |
| `/actions/plan-files/<file_id>` | GET | `plan_file` | `src/web/action_plans.py` |
| `/actions/prescription-files/<reply_id>` | GET | `order_file` | `src/web/prescriptions.py` |
| `/actions/prescriptions` | GET | `rx_list` | `src/web/prescriptions.py` |
| `/actions/prescriptions` | POST | `rx_create` | `src/web/prescriptions.py` |
| `/actions/prescriptions/<ident>/document` | GET | `prescription_document` | `src/web/mailing_documents.py` |
| `/actions/prescriptions/<prescription_id>` | GET | `rx_view` | `src/web/prescriptions.py` |
| `/actions/prescriptions/<prescription_id>/approve` | POST | `rx_approve` | `src/web/prescriptions.py` |
| `/actions/prescriptions/<prescription_id>/close` | POST | `rx_close` | `src/web/prescriptions.py` |
| `/actions/prescriptions/<prescription_id>/document.pdf` | GET | `rx_document` | `src/web/prescriptions.py` |
| `/actions/prescriptions/<prescription_id>/edit` | GET | `rx_edit` | `src/web/prescriptions.py` |
| `/actions/prescriptions/<prescription_id>/edit` | POST | `rx_update` | `src/web/prescriptions.py` |
| `/actions/prescriptions/<prescription_id>/reply` | POST | `order_reply` | `src/web/prescriptions.py` |
| `/actions/prescriptions/<prescription_id>/request` | POST | `rx_request` | `src/web/prescriptions.py` |
| `/actions/prescriptions/<prescription_id>/return` | POST | `rx_return` | `src/web/prescriptions.py` |
| `/actions/prescriptions/<prescription_id>/send` | POST | `rx_send` | `src/web/prescriptions.py` |
| `/actions/prescriptions/new` | GET | `rx_new` | `src/web/prescriptions.py` |
| `/actions/request` | POST | `actions_new` | `src/web/action_plans.py` |
| `/actions/requests/<ident>/letter` | GET | `plan_letter_preview` | `src/web/mailing_documents.py` |
| `/actions/requests/<request_id>` | GET | `actions_request` | `src/web/action_plans.py` |
| `/actions/requests/<request_id>/accept` | POST | `plan_accept` | `src/web/plan_rows.py` |
| `/actions/requests/<request_id>/count-from` | POST | `plan_count_from` | `src/web/plan_rows.py` |
| `/actions/requests/<request_id>/due` | POST | `actions_due` | `src/web/action_plans.py` |
| `/actions/requests/<request_id>/file/apply` | POST | `plan_file_apply` | `src/web/plan_roundtrip.py` |
| `/actions/requests/<request_id>/return` | POST | `plan_return` | `src/web/plan_rows.py` |
| `/actions/requests/<request_id>/review` | POST | `actions_review` | `src/web/action_plans.py` |
| `/actions/requests/<request_id>/rows/<row_id>/confirm` | POST | `plan_row_confirm` | `src/web/plan_rows.py` |
| `/actions/requests/<request_id>/rows/<row_id>/done` | POST | `plan_row_done` | `src/web/plan_rows.py` |
| `/actions/requests/<request_id>/rows/<row_id>/reject` | POST | `plan_row_reject` | `src/web/plan_rows.py` |
| `/actions/requests/<request_id>/rows/<row_id>/save` | POST | `plan_row_save` | `src/web/plan_rows.py` |
| `/actions/requests/<request_id>/rows/<row_id>/start` | POST | `plan_row_start` | `src/web/plan_rows.py` |
| `/actions/requests/<request_id>/submit` | POST | `plan_submit` | `src/web/plan_rows.py` |
| `/actions/requests/<request_id>/template.xlsx` | GET | `plan_template` | `src/web/action_plans.py` |
| `/actions/requests/<request_id>/upload` | POST | `plans_upload` | `src/web/action_plans.py` |
| `/admin` | GET | `methodology` | `src/web/app.py` |
| `/admin/bot/<code>` | POST | `methodology_bot` | `src/web/app.py` |
| `/admin/checklists` | GET | `checklists` | `src/web/app.py` |
| `/admin/checklists` | POST | `checklists_create` | `src/web/app.py` |
| `/admin/checklists/<code>/apply` | GET | `checklists_apply_preview` | `src/web/app.py` |
| `/admin/checklists/<code>/apply` | POST | `checklists_apply` | `src/web/app.py` |
| `/admin/checklists/<code>/master` | POST | `checklists_master` | `src/web/app.py` |
| `/admin/checklists/<code>/state` | POST | `checklists_state` | `src/web/app.py` |
| `/admin/important` | POST | `methodology_important` | `src/web/app.py` |
| `/admin/important/requirement` | POST | `important_requirement_setting` | `src/web/technical_settings.py` |
| `/admin/items` | POST | `methodology_add` | `src/web/app.py` |
| `/admin/items/<code>` | GET | `methodology_item` | `src/web/app.py` |
| `/admin/items/<code>` | POST | `methodology_edit` | `src/web/app.py` |
| `/admin/items/<code>/disable` | POST | `methodology_disable` | `src/web/app.py` |
| `/admin/items/<code>/restore` | POST | `methodology_restore` | `src/web/app.py` |
| `/admin/items/<code>/technical` | POST | `methodology_technical` | `src/web/app.py` |
| `/admin/publish` | POST | `methodology_publish` | `src/web/app.py` |
| `/admin/route` | POST | `methodology_route` | `src/web/app.py` |
| `/admin/scoring` | POST | `methodology_scoring` | `src/web/app.py` |
| `/admin/zones` | POST | `methodology_zone_add` | `src/web/app.py` |
| `/admin/zones/<code>/remove` | POST | `methodology_zone_remove` | `src/web/app.py` |
| `/admin/zones/<code>/rename` | POST | `methodology_zone_rename` | `src/web/app.py` |
| `/admin/zones/shares` | POST | `methodology_zone_shares` | `src/web/app.py` |
| `/administration` | GET | `administration` | `src/web/administration.py` |
| `/administration/connections/<int:token_id>/reissue` | POST | `connections_reissue` | `src/web/connections_screen.py` |
| `/administration/connections/<int:token_id>/revoke` | POST | `connections_revoke` | `src/web/connections_screen.py` |
| `/administration/connections/<int:token_id>/update` | POST | `connections_update` | `src/web/connections_screen.py` |
| `/administration/connections/health/<code>/check` | POST | `connection_health_check` | `src/web/connections_screen.py` |
| `/administration/connections/issue` | POST | `connections_issue` | `src/web/connections_screen.py` |
| `/administration/connections/keys/<service_code>/check` | POST | `service_key_check` | `src/web/connections_screen.py` |
| `/administration/connections/keys/<service_code>/delete` | POST | `service_key_delete` | `src/web/connections_screen.py` |
| `/administration/connections/keys/<service_code>/save` | POST | `service_key_save` | `src/web/connections_screen.py` |
| `/administration/dodois/<country>/check` | POST | `dodois_check` | `src/web/dodois_screen.py` |
| `/administration/dodois/<country>/disconnect` | POST | `dodois_disconnect` | `src/web/dodois_screen.py` |
| `/administration/dodois/invite` | POST | `dodois_invite_issue` | `src/web/dodois_screen.py` |
| `/administration/dodois/invite/<int:invite_id>/revoke` | POST | `dodois_invite_revoke` | `src/web/dodois_screen.py` |
| `/administration/feedback/<feedback_id>/review` | POST | `feedback_review` | `src/web/feedback.py` |
| `/administration/feedback/chat` | POST | `feedback_chat` | `src/web/feedback.py` |
| `/administration/feedback/photo/<photo_id>` | GET | `feedback_photo` | `src/web/feedback.py` |
| `/administration/home/settings` | POST | `home_setting` | `src/web/home_settings.py` |
| `/administration/mailings/<kind>/cc/add` | POST | `mailing_cc_add` | `src/web/mailings_screen.py` |
| `/administration/mailings/<kind>/cc/remove` | POST | `mailing_cc_remove` | `src/web/mailings_screen.py` |
| `/administration/mailings/<kind>/content` | POST | `mailing_content_save` | `src/web/mailings_content.py` |
| `/administration/mailings/inspection/template` | POST | `mailing_template_save` | `src/web/mailings_screen.py` |
| `/administration/plans/settings` | POST | `action_plan_setting` | `src/web/plan_archive.py` |
| `/api/v1/aggregators/ratings` | GET | `swarm_api_aggregators` | `src/web/swarm_api.py` |
| `/api/v1/inspections` | GET | `swarm_api_inspections` | `src/web/swarm_api.py` |
| `/api/v1/inspections/<inspection_id>` | GET | `swarm_api_inspection` | `src/web/swarm_api.py` |
| `/api/v1/inspections/violations` | GET | `swarm_api_inspection_violations` | `src/web/swarm_api.py` |
| `/api/v1/maps/ratings` | GET | `swarm_api_maps` | `src/web/swarm_api.py` |
| `/api/v1/performance` | GET | `swarm_api_performance` | `src/web/swarm_api.py` |
| `/api/v1/ratings/checkups` | GET | `swarm_api_checkups` | `src/web/swarm_api.py` |
| `/api/v1/ratings/scores` | GET | `swarm_api_scores` | `src/web/swarm_api.py` |
| `/api/v1/ratings/violations` | GET | `swarm_api_violations` | `src/web/swarm_api.py` |
| `/api/v1/sales` | GET | `swarm_api_sales` | `src/web/swarm_api.py` |
| `/auth/google/callback` | GET | `google_callback` | `src/web/auth.py` |
| `/auth/google/mail` | GET | `google_mail_callback` | `src/web/letter_draft.py` |
| `/calendar` | GET | `calendar` | `src/web/calendar_screen.py` |
| `/calendar/trips` | POST | `trip_create` | `src/web/calendar_screen.py` |
| `/calendar/trips/<trip_id>` | POST | `trip_update` | `src/web/calendar_screen.py` |
| `/calendar/trips/<trip_id>/delete` | POST | `trip_delete` | `src/web/calendar_screen.py` |
| `/calendar/trips/<trip_id>/steps` | POST | `trip_step_add` | `src/web/calendar_screen.py` |
| `/calendar/trips/<trip_id>/steps/<step_id>` | POST | `trip_step_update` | `src/web/calendar_screen.py` |
| `/calendar/trips/<trip_id>/steps/<step_id>/delete` | POST | `trip_step_delete` | `src/web/calendar_screen.py` |
| `/countries` | GET | `countries_alias` | `src/web/app.py` |
| `/country` | GET | `country_index` | `src/web/app.py` |
| `/country/<code>` | GET | `country` | `src/web/app.py` |
| `/country/<code>/batch-letter/draft` | POST | `batch_letter_draft` | `src/web/batch_letter.py` |
| `/country/<code>/batch-letter/save` | POST | `batch_letter_save` | `src/web/batch_letter.py` |
| `/country/<code>/settings/contacts` | POST | `country_contact_save` | `src/web/country_contacts_actions.py` |
| `/country/<code>/settings/contacts/<ident>/delete` | POST | `country_contact_delete` | `src/web/country_contacts_actions.py` |
| `/country/<code>/settings/developer` | POST | `country_set_developer` | `src/web/country_settings.py` |
| `/country/<code>/settings/report-langs` | POST | `country_set_report_langs` | `src/web/country_settings.py` |
| `/country/<code>/settings/space` | POST | `country_set_space` | `src/web/country_settings.py` |
| `/country/<code>/unit-alias` | POST | `unit_alias_add` | `src/web/unit_profile_edit.py` |
| `/country/<code>/unit-profile` | POST | `unit_profile_save` | `src/web/unit_profile_edit.py` |
| `/country/<code>/unit-rename` | POST | `unit_rename` | `src/web/unit_profile_edit.py` |
| `/country/<code>/units/new` | GET | `unit_new` | `src/web/unit_add.py` |
| `/country/<code>/units/new` | POST | `unit_create` | `src/web/unit_add.py` |
| `/country/filter` | POST | `country_filter` | `src/web/country_filter.py` |
| `/dodois/connect/<token>` | GET | `dodois_connect` | `src/web/dodois_connect.py` |
| `/dodois/connect/<token>/start` | POST | `dodois_connect_start` | `src/web/dodois_connect.py` |
| `/dodois/connect/<token>/status` | GET | `dodois_connect_status` | `src/web/dodois_connect.py` |
| `/feedback` | POST | `feedback_send` | `src/web/feedback.py` |
| `/inspections` | GET | `registry` | `src/web/app.py` |
| `/inspections/<inspection_id>` | GET | `card` | `src/web/app.py` |
| `/inspections/<inspection_id>/accept` | POST | `do_accept` | `src/web/app.py` |
| `/inspections/<inspection_id>/findings` | POST | `do_add_finding` | `src/web/app.py` |
| `/inspections/<inspection_id>/findings/<finding_id>/delete` | POST | `do_delete_finding` | `src/web/app.py` |
| `/inspections/<inspection_id>/findings/<finding_id>/photos` | POST | `do_add_photo` | `src/web/app.py` |
| `/inspections/<inspection_id>/findings/<finding_id>/revise` | POST | `do_revise` | `src/web/app.py` |
| `/inspections/<inspection_id>/letter` | GET | `letter` | `src/web/app.py` |
| `/inspections/<inspection_id>/letter/draft` | POST | `letter_draft` | `src/web/letter_draft.py` |
| `/inspections/<inspection_id>/letter/save` | POST | `save_letter` | `src/web/app.py` |
| `/inspections/<inspection_id>/move` | POST | `do_move` | `src/web/app.py` |
| `/inspections/<inspection_id>/notes` | POST | `inspection_notes_save` | `src/web/inspection_notes.py` |
| `/inspections/<inspection_id>/photos/<photo_id>` | GET | `photo` | `src/web/app.py` |
| `/inspections/<inspection_id>/photos/<photo_id>/delete` | POST | `do_delete_photo` | `src/web/app.py` |
| `/inspections/<inspection_id>/repairs/<finding_id>/review/<decision>` | POST | `inspection_repair_review` | `src/web/inspection_remediation.py` |
| `/inspections/<inspection_id>/repairs/<finding_id>/submit` | POST | `inspection_repair_submit` | `src/web/inspection_remediation.py` |
| `/inspections/<inspection_id>/report` | GET | `report` | `src/web/app.py` |
| `/inspections/<inspection_id>/retract` | POST | `do_retract` | `src/web/app.py` |
| `/inspections/<inspection_id>/suggest` | POST | `do_suggest` | `src/web/app.py` |
| `/inspections/<inspection_id>/technical` | POST | `do_technical_confirm` | `src/web/app.py` |
| `/inspections/<inspection_id>/technical-photos/<check_id>/<zone>` | GET | `technical_photo_editor` | `src/web/technical_photos.py` |
| `/inspections/<inspection_id>/technical-photos/<check_id>/<zone>` | POST | `technical_photo_save` | `src/web/technical_photos.py` |
| `/inspections/<inspection_id>/technical-photos/files/<photo_id>` | GET | `technical_photo_file` | `src/web/technical_photos.py` |
| `/inspections/<inspection_id>/work` | POST | `inspection_work_add` | `src/web/inspection_followup.py` |
| `/inspections/<inspection_id>/work/<entry_id>/file` | GET | `inspection_work_file` | `src/web/inspection_followup.py` |
| `/inspections/<inspection_id>/work/<entry_id>/preview` | GET | `inspection_work_preview` | `src/web/inspection_followup.py` |
| `/inspections/technical` | GET | `technical_screen` | `src/web/technical_condition.py` |
| `/login` | GET, POST | `login` | `src/web/auth.py` |
| `/login/google` | GET | `google_start` | `src/web/auth.py` |
| `/login/passkey/options` | POST | `passkey_login_options` | `src/web/passkey_login.py` |
| `/login/passkey/verify` | POST | `passkey_login_verify` | `src/web/passkey_login.py` |
| `/login/second-step` | GET | `second_step_page` | `src/web/second_step.py` |
| `/login/second-step/code` | POST | `second_step_code` | `src/web/second_step.py` |
| `/login/second-step/passkey/create` | POST | `second_step_passkey_create` | `src/web/second_step.py` |
| `/login/second-step/passkey/create-options` | POST | `second_step_passkey_create_options` | `src/web/second_step.py` |
| `/login/second-step/passkey/options` | POST | `second_step_passkey_options` | `src/web/second_step.py` |
| `/login/second-step/passkey/verify` | POST | `second_step_passkey_verify` | `src/web/second_step.py` |
| `/logout` | POST | `logout` | `src/web/auth.py` |
| `/oauth/authorize` | GET, POST | `oauth_authorize` | `src/web/oauth.py` |
| `/oauth/register` | POST | `oauth_register` | `src/web/oauth.py` |
| `/oauth/token` | POST | `oauth_token` | `src/web/oauth.py` |
| `/osb` | GET | `osb` | `src/web/osb.py` |
| `/overview` | GET | `overview` | `src/web/app.py` |
| `/photo-upload/<token>` | POST | `photo_upload_post` | `src/web/photo_upload.py` |
| `/plans` | GET | `plans` | `src/web/action_plans.py` |
| `/plans/files/<file_id>` | GET | `plan_file_legacy` | `src/web/action_plans.py` |
| `/prescriptions` | GET | `orders` | `src/web/prescriptions.py` |
| `/prescriptions/<prescription_id>` | GET | `order` | `src/web/prescriptions.py` |
| `/prescriptions/files/<reply_id>` | GET | `order_file_legacy` | `src/web/prescriptions.py` |
| `/quality` | GET | `quality` | `src/web/quality_page.py` |
| `/quality/aggregator` | POST | `quality_manual_save` | `src/web/quality_inputs.py` |
| `/quality/history` | GET | `quality_history` | `src/web/quality_page.py` |
| `/ratings` | GET | `ratings` | `src/web/ratings.py` |
| `/ratings/<any(overview,matrix,rs,rko,clients,maps,agg,risk,violations,compare,inspections):key>` | GET | `ratings_section` | `src/web/ratings.py` |
| `/ratings/aggregators/absent` | POST | `aggregators_absent` | `src/web/aggregators_actions.py` |
| `/ratings/aggregators/pin` | POST | `aggregators_pin` | `src/web/aggregators_actions.py` |
| `/ratings/aggregators/present` | POST | `aggregators_present` | `src/web/aggregators_actions.py` |
| `/ratings/aggregators/unpin` | POST | `aggregators_unpin` | `src/web/aggregators_actions.py` |
| `/ratings/aggregators/update` | POST | `ratings_agg_update` | `src/web/ratings.py` |
| `/ratings/countries` | POST | `ratings_developer` | `src/web/ratings.py` |
| `/ratings/country/<code>/<any(overview,matrix,rs,rko,clients,maps,agg,risk,violations,compare,inspections):key>` | GET | `ratings_country` | `src/web/ratings.py` |
| `/ratings/coverage` | GET | `ratings_coverage` | `src/web/ratings.py` |
| `/ratings/coverage/link` | POST | `ratings_coverage_link` | `src/web/ratings.py` |
| `/ratings/hard-rules` | POST | `ratings_rule_add` | `src/web/ratings.py` |
| `/ratings/hard-rules/<int:rule_id>/delete` | POST | `ratings_rule_remove` | `src/web/ratings.py` |
| `/ratings/import` | POST | `ratings_upload` | `src/web/ratings.py` |
| `/ratings/imports` | GET | `ratings_imports` | `src/web/ratings.py` |
| `/ratings/settings` | POST | `ratings_settings` | `src/web/ratings.py` |
| `/ratings/sheet-sync` | POST | `ratings_sheet_sync` | `src/web/ratings.py` |
| `/settings` | GET | `settings_page` | `src/web/settings_screen.py` |
| `/settings/avatar` | GET | `settings_avatar` | `src/web/settings_screen.py` |
| `/settings/bot-link` | POST | `settings_bot_link` | `src/web/settings_screen.py` |
| `/settings/bot-unlink` | POST | `settings_bot_unlink` | `src/web/settings_screen.py` |
| `/settings/calendar-notice` | POST | `calendar_notice_settings` | `src/web/calendar_tracking.py` |
| `/settings/chatgpt-token` | POST | `settings_chatgpt_token` | `src/web/settings_screen.py` |
| `/settings/claude-revoke` | POST | `settings_claude_revoke` | `src/web/settings_screen.py` |
| `/settings/claude-token` | POST | `settings_claude_token` | `src/web/settings_screen.py` |
| `/settings/claude-token-revoke` | POST | `settings_claude_token_revoke` | `src/web/settings_screen.py` |
| `/settings/confirm` | GET | `reauth_confirm` | `src/web/reauth.py` |
| `/settings/confirm` | POST | `reauth_confirm_password` | `src/web/reauth.py` |
| `/settings/confirm/google` | POST | `reauth_confirm_google` | `src/web/reauth.py` |
| `/settings/continue` | POST | `settings_continue` | `src/web/settings_screen.py` |
| `/settings/google-calendar` | POST | `settings_calendar_on` | `src/web/settings_screen.py` |
| `/settings/google-calendar-off` | POST | `settings_calendar_off` | `src/web/settings_screen.py` |
| `/settings/google-link` | POST | `settings_google_link` | `src/web/settings_screen.py` |
| `/settings/google-unlink` | POST | `settings_google_unlink` | `src/web/settings_screen.py` |
| `/settings/lang` | POST | `settings_lang` | `src/web/ui_lang.py` |
| `/settings/menu` | GET | `settings_menu` | `src/web/settings_screen.py` |
| `/settings/notifications` | GET | `notifications_menu` | `src/web/notifications.py` |
| `/settings/notifications/<int:notification_id>/read` | POST | `notifications_read` | `src/web/notifications.py` |
| `/settings/notifications/read-all` | POST | `notifications_read_all` | `src/web/notifications.py` |
| `/settings/onboarding` | POST | `settings_onboarding` | `src/web/onboarding_screen.py` |
| `/settings/password` | POST | `settings_own_password` | `src/web/settings_screen.py` |
| `/settings/security` | GET | `security_page` | `src/web/security_screen.py` |
| `/settings/security/backup/generate` | POST | `security_backup_generate` | `src/web/security_screen.py` |
| `/settings/security/passkey/<passkey_id>/delete` | POST | `security_passkey_delete` | `src/web/security_screen.py` |
| `/settings/security/passkey/options` | POST | `security_passkey_options` | `src/web/security_screen.py` |
| `/settings/security/passkey/register` | POST | `security_passkey_register` | `src/web/security_screen.py` |
| `/settings/security/prove` | POST | `security_prove_code` | `src/web/second_step.py` |
| `/settings/security/relogin` | POST | `security_relogin` | `src/web/security_screen.py` |
| `/settings/security/totp/confirm` | POST | `security_totp_confirm` | `src/web/security_screen.py` |
| `/settings/security/totp/remove` | POST | `security_totp_remove` | `src/web/security_screen.py` |
| `/settings/security/totp/start` | POST | `security_totp_start` | `src/web/security_screen.py` |
| `/settings/sign-ins` | GET | `settings_signins` | `src/web/journal_screen.py` |
| `/settings/sign-out-everywhere` | POST | `settings_sign_out_everywhere` | `src/web/settings_screen.py` |
| `/settings/updates` | GET | `product_updates_history` | `src/web/product_updates.py` |
| `/settings/updates/<release_id>/read` | POST | `product_updates_read` | `src/web/product_updates.py` |
| `/space/peek` | POST | `space_peek` | `src/web/peek.py` |
| `/static/<path:filename>` | GET | `static` | (библиотека) |
| `/tg/walk` | GET | `walk_page` | `src/web/walk_proxy.py` |
| `/tg/walk/app` | POST | `walk_app` | `src/web/walk_proxy.py` |
| `/tg/walk/batch` | POST | `walk_batch` | `src/web/walk_proxy.py` |
| `/tg/walk/data` | POST | `walk_data` | `src/web/walk_proxy.py` |
| `/tg/walk/finding` | POST | `walk_finding` | `src/web/walk_proxy.py` |
| `/tg/walk/hint` | POST | `walk_hint` | `src/web/walk_proxy.py` |
| `/tg/walk/info` | POST | `walk_info` | `src/web/walk_proxy.py` |
| `/tg/walk/level` | POST | `walk_level` | `src/web/walk_proxy.py` |
| `/tg/walk/oversight` | POST | `walk_oversight` | `src/web/walk_proxy.py` |
| `/tg/walk/photo` | POST | `walk_photo` | `src/web/walk_proxy.py` |
| `/tg/walk/photo/view` | POST | `walk_photo_view` | `src/web/walk_proxy.py` |
| `/tg/walk/start` | POST | `walk_start` | `src/web/walk_proxy.py` |
| `/tg/walk/suggest` | POST | `walk_suggest` | `src/web/walk_proxy.py` |
| `/tg/walk/technical` | POST | `walk_technical` | `src/web/walk_proxy.py` |
| `/tg/walk/transcribe` | POST | `walk_voice` | `src/web/walk_proxy.py` |
| `/tg/walk/translate` | POST | `walk_translate` | `src/web/walk_proxy.py` |
| `/tg/walk/updates` | POST | `walk_updates` | `src/web/walk_proxy.py` |
| `/tg/walk/updates/read` | POST | `walk_updates_read` | `src/web/walk_proxy.py` |
| `/tg/walk/visual/api/<path:name>` | GET | `walk_preview_api` | `src/web/walk_proxy.py` |
| `/tg/walk/visual/api/<path:name>` | POST | `walk_preview_api` | `src/web/walk_proxy.py` |
| `/tg/walk/visual/app/<path:name>` | GET | `walk_preview_ui` | `src/web/walk_proxy.py` |
| `/training` | GET | `training_index` | `src/web/training_page.py` |
| `/training/<code>` | GET | `training` | `src/web/training_page.py` |
| `/units/<unit_id>` | GET | `unit` | `src/web/app.py` |
| `/users` | GET | `users` | `src/web/users_screen.py` |
| `/users/add` | POST | `add_user` | `src/web/users_screen.py` |
| `/users/bot-unlink` | POST | `bot_unlink` | `src/web/users_screen.py` |
| `/users/cancel-deletion` | POST | `cancel_user_deletion` | `src/web/users_deletion_screen.py` |
| `/users/delete` | POST | `delete_user` | `src/web/users_deletion_screen.py` |
| `/users/email` | POST | `user_email` | `src/web/users_screen.py` |
| `/users/events/seen` | POST | `partner_event_seen` | `src/web/users_screen.py` |
| `/users/freeze` | POST | `freeze_user` | `src/web/users_screen.py` |
| `/users/name-latin` | POST | `user_name_latin` | `src/web/users_screen.py` |
| `/users/reset-second-factor` | POST | `reset_second_factor` | `src/web/users_screen.py` |
| `/users/role` | POST | `user_role` | `src/web/users_screen.py` |
| `/users/spaces/add` | POST | `add_space` | `src/web/users_screen.py` |
| `/users/spaces/countries` | POST | `space_countries` | `src/web/users_screen.py` |
| `/users/spaces/freeze` | POST | `freeze_space` | `src/web/users_screen.py` |
| `/users/spaces/limits` | POST | `space_limits_save` | `src/web/users_screen.py` |
| `/users/spaces/merge/confirm` | POST | `space_merge_confirm` | `src/web/space_merge_screen.py` |
| `/users/spaces/merge/preview` | POST | `space_merge_preview` | `src/web/space_merge_screen.py` |
| `/users/spaces/model-key/<action>` | POST | `space_model_key` | `src/web/space_model_keys.py` |
| `/users/spaces/unfreeze` | POST | `unfreeze_space` | `src/web/users_screen.py` |
| `/users/unfreeze` | POST | `unfreeze_user` | `src/web/users_screen.py` |
| `/welcome` | GET | `landing` | `src/web/landing.py` |

**Мини-апп обхода (`src/web/walk_app.py: create_walk_app`)** — 21 маршрутов

| Путь | Методы | Endpoint | Файл |
|---|---|---|---|
| `/static/<path:filename>` | GET | `static` | (библиотека) |
| `/tg/walk` | GET | `walk_page` | `src/web/walk.py` |
| `/tg/walk/app` | POST | `walk_app` | `src/web/walk_settings.py` |
| `/tg/walk/batch` | POST | `walk_batch` | `src/web/walk_batch.py` |
| `/tg/walk/data` | POST | `walk_data` | `src/web/walk.py` |
| `/tg/walk/finding` | POST | `walk_finding` | `src/web/walk_write.py` |
| `/tg/walk/hint` | POST | `walk_hint` | `src/web/walk_suggest.py` |
| `/tg/walk/info` | POST | `walk_info` | `src/web/walk_write.py` |
| `/tg/walk/level` | POST | `walk_level` | `src/web/walk_level.py` |
| `/tg/walk/oversight` | POST | `walk_oversight` | `src/web/walk_oversight.py` |
| `/tg/walk/photo` | POST | `walk_photo` | `src/web/walk_write.py` |
| `/tg/walk/photo/view` | POST | `walk_photo_view` | `src/web/walk_write.py` |
| `/tg/walk/start` | POST | `walk_start` | `src/web/walk_start.py` |
| `/tg/walk/suggest` | POST | `walk_suggest` | `src/web/walk_suggest.py` |
| `/tg/walk/technical` | POST | `walk_technical` | `src/web/walk_technical.py` |
| `/tg/walk/transcribe` | POST | `walk_voice` | `src/web/walk_voice.py` |
| `/tg/walk/translate` | POST | `walk_translate` | `src/web/walk_translate.py` |
| `/tg/walk/updates` | POST | `walk_updates` | `src/web/walk_updates.py` |
| `/tg/walk/updates/read` | POST | `walk_updates_read` | `src/web/walk_updates.py` |
| `/tg/walk/visual/api/<path:name>` | GET, POST | `walk_preview_api` | `src/web/walk_preview_gateway.py` |
| `/tg/walk/visual/app/<path:name>` | GET | `walk_preview_ui` | `src/web/walk_preview_gateway.py` |
<!-- map:end -->

## Инструменты MCP

<!-- map:begin mcp -->
Всего **86** инструментов (checklist — 34, checklist_source — 2, import — 19, inspections — 7, letter — 2, move — 1, plan — 11, ratings — 2, ratings_read — 7, retraction — 1).

| Инструмент | Вид | Класс | Что делает (описание для агента) | Обработчик |
|---|---|---|---|---|
| `add_checklist_item` | checklist | write | Add a checklist item | `src/mcp/checklist_tools.py` |
| `add_photo_cue` | checklist | write | Add one cue row to the synonym dictionary, storing a new methodology version beside the one in force — the version in… | `src/mcp/checklist_tools.py` |
| `add_zone` | checklist | write | Add a physical zone (e.g | `src/mcp/checklist_tools.py` |
| `apply_checklist` | checklist | destructive | Apply a checklist to production: inspections are scored against it from now on | `src/mcp/checklists_tools.py` |
| `checklist_item` | checklist | read | Read one checklist item together with its D1/D2/D3 criteria — the only source of what makes a finding D1 versus D2… | `src/mcp/checklist_tools.py` |
| `checklist_items` | checklist | read | List the checklist items of one methodology version, in file order, together with the version's zones | `src/mcp/checklist_tools.py` |
| `checklist_meta` | checklist | read | Read one checklist's card: code, both names, state, whether it is applied to production and which edition it publishes | `src/mcp/checklists_tools.py` |
| `checklist_versions` | checklist | read | List every stored checklist version, newest first | `src/mcp/checklist_tools.py` |
| `checklists` | checklist | read | List the checklists visible to this tenant: code, names, state (draft / active / retired) and which one is applied to… | `src/mcp/checklists_tools.py` |
| `configure_checklist` | checklist | destructive | Edit a checklist edition through the same validated version store as the website constructor | `src/mcp/checklist_tools.py` |
| `create_checklist` | checklist | write | Create a new checklist from the blank: an empty item list, one zone at 100 per cent and blank scoring rates | `src/mcp/checklists_tools.py` |
| `edit_checklist_item` | checklist | write | Edit fields of an existing checklist item | `src/mcp/checklist_tools.py` |
| `edit_photo_cue` | checklist | write | Change one cue row of the synonym dictionary — its codes, its phrase, or both — storing a new methodology version… | `src/mcp/checklist_tools.py` |
| `learned_phrases` | checklist | read | Show the synonym map: the wordings auditors actually used on site that the product has learned, and the checklist item… | `src/mcp/phrases.py` |
| `photo_cue_suggestions` | checklist | read | Report where the model has been systematically wrong, and propose what to add to the synonym dictionary because of it | `src/mcp/checklist_tools.py` |
| `photo_cues` | checklist | read | Read the synonym dictionary of one methodology version: the sections and the cue rows inside them, each a phrase an… | `src/mcp/checklist_tools.py` |
| `publish_checklist_version` | checklist | destructive | Make a stored checklist version the one the audit engine scores inspections by | `src/mcp/checklist_tools.py` |
| `remove_checklist_item` | checklist | destructive | Disable a checklist item | `src/mcp/checklist_tools.py` |
| `remove_photo_cue` | checklist | destructive | Remove one cue row from the synonym dictionary, storing a new methodology version beside the one in force | `src/mcp/checklist_tools.py` |
| `remove_zone` | checklist | destructive | Remove a physical zone | `src/mcp/checklist_tools.py` |
| `rename_checklist` | checklist | write | Change a checklist's names | `src/mcp/checklists_tools.py` |
| `rename_zone` | checklist | write | Rename a zone: change the Russian and/or English name the auditor sees on site and the partner reads in the report | `src/mcp/checklist_tools.py` |
| `repoint_learned_phrase` | checklist | destructive | Point a learned wording at a different checklist item — and bring a retracted one back into work | `src/mcp/phrases.py` |
| `restore_checklist_item` | checklist | write | Re-enable a checklist item previously disabled by remove_checklist_item | `src/mcp/checklist_tools.py` |
| `retract_learned_phrase` | checklist | destructive | Retract a learned wording from the synonym map, so that it stops matching and stops proposing a record | `src/mcp/phrases.py` |
| `route` | checklist | read | Read the walking route of one methodology version: the order in which the auditor physically walks the pizzeria … | `src/mcp/checklist_tools.py` |
| `scoring` | checklist | read | Read the deduction rates of a checklist edition: the starting percentage, the price of each violation class and the… | `src/mcp/checklist_tools.py` |
| `set_checklist_bot_access` | checklist | write | Open a checklist to auditors in the Telegram bot, or close it | `src/mcp/checklists_tools.py` |
| `set_checklist_state` | checklist | destructive | Set a checklist's state: draft, active or retired | `src/mcp/checklists_tools.py` |
| `set_photo_cue_zone` | checklist | write | Set the object's zone on one cue row of the synonym dictionary, storing a new methodology version beside the one in… | `src/mcp/checklist_tools.py` |
| `set_route` | checklist | destructive | Set the walking route: the order in which the auditor goes through the pizzeria | `src/mcp/checklist_tools.py` |
| `set_scoring` | checklist | destructive | Set the deduction rates of the checklist: starting percentage, the price of a D1 and of a D2 violation, and how much… | `src/mcp/checklist_tools.py` |
| `set_zone_shares` | checklist | destructive | Set the share (weight in the score) of zones that already exist | `src/mcp/checklist_tools.py` |
| `uncovered_phrases` | checklist | read | List the words auditors say on site that still produce no record, most frequent first, with the zone each was said in… | `src/mcp/checklist_tools.py` |
| `checklist_source` | checklist_source | read | Read the checklist the caller is audited against: its items (what is checked), the violation classes each item can… | `src/mcp/checklist_source.py` |
| `checklist_source_item` | checklist_source | read | Read one item of the checklist the caller is audited against, together with the D1/D2/D3 criteria that decide which… | `src/mcp/checklist_source.py` |
| `create_unit` | import | write | Add a NEW unit (pizzeria) to the unit directory — for when import_create_inspection says the unit does not exist | `src/mcp/imports.py` |
| `import_accept_inspection` | import | destructive | Accept an imported draft after the person has checked it (the person who imported it accepts it) | `src/mcp/imports.py` |
| `import_add_finding` | import | write | Add one finding from the report to an imported draft | `src/mcp/imports.py` |
| `import_add_findings` | import | write | Add SEVERAL findings to an imported draft in one call (up to 50) | `src/mcp/import_batch.py` |
| `import_add_photo` | import | write | Attach a photo from the old report to one finding of an imported draft | `src/mcp/imports.py` |
| `import_clear_photos` | import | destructive | Remove ALL photos of ONE finding of an imported DRAFT | `src/mcp/import_photos.py` |
| `import_create_inspection` | import | write | Start entering ONE inspection after the fact: creates a DRAFT with no findings | `src/mcp/imports.py` |
| `import_discard_draft` | import | destructive | Delete an imported DRAFT entirely, with its findings and photos — e.g | `src/mcp/imports.py` |
| `import_edit_finding` | import | write | Correct one finding of an imported draft by its number n | `src/mcp/imports.py` |
| `import_edit_inspection` | import | write | Correct the HEADER of an imported DRAFT before it is accepted: the inspection date, the unit (pizzeria), the auditor… | `src/mcp/imports.py` |
| `import_get_inspection` | import | read | Read an imported inspection (draft or accepted): its mode, header and findings with their numbers | `src/mcp/imports.py` |
| `import_info_fields` | import | read | Read the INFORMATION part of a current-mode imported DRAFT: the fields the bot asks at the end of an inspection and the… | `src/mcp/import_info.py` |
| `import_list_drafts` | import | read | List this space's imported drafts that are not accepted yet: mode (history/current), unit, date, checklist version… | `src/mcp/imports.py` |
| `import_match_findings` | import | read | Read-only: for ALL dictated findings at once (up to 50), pick the checklist item, class and zone with the SAME pipeline… | `src/mcp/import_match.py` |
| `import_remove_finding` | import | destructive | Remove one finding (with its photos) from an imported draft by its number n | `src/mcp/imports.py` |
| `import_remove_photo` | import | destructive | Remove ONE photo from a finding of an imported DRAFT — e.g | `src/mcp/import_photos.py` |
| `import_set_info` | import | write | Record answers to information fields of a current-mode imported DRAFT (values = {code: answer}) | `src/mcp/import_info.py` |
| `import_suggest_items` | import | read | Read-only: pick the checklist item, class and zone for ONE finding — the same pipeline as import_match_findings and the… | `src/mcp/import_suggest.py` |
| `import_upload_photos` | import | write | Upload the photos attached to the chat to ONE imported draft | `src/mcp/import_photo_link.py` |
| `batch_letter` | inspections | read | Read ONE joint partner letter for several recorded inspections of one country of the caller's space, as text for a… | `src/mcp/tools.py` |
| `findings_by_unit` | inspections | read | These are our own on-site checklist inspections, not the Dodo ratings RS/RKO (those live in ratings_summary… | `src/mcp/tools.py` |
| `get_inspection` | inspections | read | Read one recorded inspection of the caller's tenant in full: its header, the score breakdown (percentage, letter grade… | `src/mcp/tools.py` |
| `inspection_letter` | inspections | read | Read the partner letter of one recorded inspection of the caller's tenant, as text for a human to paste into mail and… | `src/mcp/tools.py` |
| `list_inspections` | inspections | read | These are our own on-site checklist inspections, not the Dodo ratings RS/RKO (those live in ratings_summary… | `src/mcp/tools.py` |
| `network_summary` | inspections | read | Summarize the caller's tenant network over a date range: how many inspections and units, total findings, the… | `src/mcp/tools.py` |
| `unit_history` | inspections | read | These are our own on-site checklist inspections, not the Dodo ratings RS/RKO (those live in ratings_summary… | `src/mcp/tools.py` |
| `save_batch_letter` | letter | write | Save the joint partner letter for several inspections of one country, the same way the Save button of the joint-letter… | `src/mcp/letter_save.py` |
| `save_inspection_letter` | letter | write | Save the partner letter into one recorded inspection of the caller's space, the same way the Save button on the site… | `src/mcp/letter_save.py` |
| `move_inspection` | move | write | Correct the date and/or the unit (pizzeria) of an inspection that is already accepted (or waiting for acceptance) — the… | `src/mcp/move.py` |
| `accept_action_plan` | plan | write | Accept an action plan that waits for review: it goes to work and the partner is notified | `src/mcp/plans.py` |
| `confirm_plan_row` | plan | write | Confirm a plan row the partner marked done; when the last row is confirmed the plan closes | `src/mcp/plans.py` |
| `fill_plan_row` | plan | write | Fill a plan row while the plan waits for rows: measure (what we do), responsible, reason and the own due date… | `src/mcp/plans.py` |
| `finish_plan_row` | plan | write | Mark a plan row 'done': it goes to the management company for confirmation | `src/mcp/plans.py` |
| `get_action_plan` | plan | read | One action plan: header, the comment of the last return, and its rows — each with item code, class (D1-D3), zone, the… | `src/mcp/plans.py` |
| `list_action_plans` | plan | read | List correction (action) plans in your scope: a partner sees plans of its countries, the management company sees all | `src/mcp/plans.py` |
| `return_action_plan` | plan | write | Return an action plan that waits for review to the partner for rework, with a mandatory comment (what to fix) the… | `src/mcp/plans.py` |
| `return_plan_row` | plan | write | Return a plan row the partner marked done, with a mandatory reason (what is wrong) the partner sees | `src/mcp/plans.py` |
| `set_plan_count_from` | plan | write | Move the start of the countdown of an action plan (D613): the plan due date and the due dates of all rows except… | `src/mcp/plans.py` |
| `start_plan_row` | plan | write | Mark a row of an accepted plan 'taken into work' | `src/mcp/plans.py` |
| `submit_action_plan` | plan | write | Send the filled action plan to the management company for review | `src/mcp/plans.py` |
| `import_ratings` | ratings | write | Upload a ratings file into Decimus (standards and customer-experience ratings, IMF only) | `src/mcp/ratings_tools.py` |
| `request_aggregators_update` | ratings | write | Запросить внеочередное обновление оценок пиццерий в агрегаторах доставки (Wolt, Glovo, Bolt Food, Yemeksepeti, Trendyol… | `src/mcp/ratings_tools.py` |
| `aggregators_status` | ratings_read | read | Состояние сбора оценок в агрегаторах доставки: по каждому — когда был последний сбор, чем кончился (ok, failed или… | `src/mcp/ratings_read.py` |
| `dodois_status` | ratings_read | read | Состояние подключений Dodo IS по странам: подключена ли страна, когда привязана, через кого, состояние и причина, когда… | `src/mcp/dodois_read.py` |
| `quality_summary` | ratings_read | read | Read the full monthly Quality page data by country and pizzeria: RS/RKO, customer ratings (overall and dine-in/delivery… | `src/mcp/ratings_read.py` |
| `ratings_summary` | ratings_read | read | РС и РКО — рейтинги Dodo из таблицы контроля «база рейтингов» и выгрузок Dodo IS, а не наши выездные проверки по… | `src/mcp/ratings_read.py` |
| `ratings_unit_periods` | ratings_read | read | Разбивка одной пиццерии по периодам рейтинга РС и РКО — рейтингов Dodo из таблицы контроля «база рейтингов» и выгрузок… | `src/mcp/ratings_read.py` |
| `ratings_units` | ratings_read | read | РС и РКО — рейтинги Dodo из таблицы контроля «база рейтингов» и выгрузок Dodo IS, а не наши выездные проверки по… | `src/mcp/ratings_read.py` |
| `sales_summary` | ratings_read | read | Read monthly Dodo IS sales by country and pizzeria: revenue with currency, orders, average check… | `src/mcp/ratings_read.py` |
| `retract_inspection` | retraction | destructive | Retract a finalized inspection from the history | `src/mcp/retraction.py` |
<!-- map:end -->

### Локальные инструменты моста (вручную, не из каталога)

Выполняются **мостом на машине пользователя** (`tools/mcp_bridge.sh`, D583), на сервер не уходят и в таблицу выше не попадают: мост дописывает их к ответу сервера на `tools/list`. Нужны `jq`, `sips`, `base64`, `curl` (штатные в macOS); без `jq` не объявляются. Подключение Claude Code по прямому HTTP (без моста) их не имеет — фото тогда через `import_upload_photos` из песочницы.

| Инструмент | Что делает | Где |
|---|---|---|
| `local_photo_folder` | Папка с фото на машине человека (только внутри `$HOME`, без подпапок и ссылок): имена файлов и уменьшенные копии JPEG ~768 px как ImageContent, порциями (`offset`/`limit`, до 60). HEIC конвертируется через `sips` | `tools/mcp_bridge.sh` |
| `local_attach_photos` | Оригиналы из той же папки к находкам черновика: мост сам берёт у сервера адрес (`import_upload_photos` → поле `upload_target`, не показывается человеку) и шлёт multipart. `replace: true` (D627) — кадры записи заменяются: прежние снимаются, только если легли все новые (в ответе `replaced` по записи); все кадры записи — одним запросом (до 20 МБ), иначе запись отказана целиком | `tools/mcp_bridge.sh` |

**Самообновление моста (D626).** Мост, поставленный командой установки, лежит в `~/.decimus/bin/mcp_bridge.sh` (у настольного ChatGPT, D695, — в `~/.decimus/chatgpt/mcp_bridge.sh`, ставит `/setup/chatgpt`) и сам не менялся — поэтому новые локальные инструменты доходили только до свежих установок. Теперь на старте он спрашивает сервер и заменяет себя. Версия — строка `BRIDGE_VERSION=<число>` в шапке `tools/mcp_bridge.sh`; **правка моста, которую надо донести до уже поставленных, поднимает её на единицу** (мост без этой строки обновиться не может — такие ставятся заново командой установки). Двери сервера (`src/mcp/install.py`, `src/mcp/server.py`), обе только с токеном (401 без него, пределы как у POST):

| Адрес | Ответ |
|---|---|
| `GET /bridge` | JSON `{"version": <число>, "sha256": "<64 hex>"}` — версия и отпечаток актуального моста |
| `GET /bridge/script` | сам файл моста, ровно те байты, что установщик кладёт на диск |

Переменные окружения моста: `DECIMUS_MCP_NO_UPDATE=1` выключает проверку; `DECIMUS_BRIDGE_UPDATED` ставит сам мост перед `exec`, чтобы не зациклиться.

## Переменные окружения

Читаются кодом в `src/`, `tools/`, `scripts/`, `engine/`. «Нет» в последней колонке
допустимо только для переменных, которые задаёт сам код подпроцессу или рычаг
сборки, и причина тут же; остальные обязаны быть в `.env.example`.

<!-- map:begin env -->
| Переменная | Где читается | В `.env.example` |
|---|---|---|
| `ACTION_PLANS_ENABLED` | `src/domain/features.py` | да |
| `ADMIN_PUBLIC_URL` | `src/domain/public_urls.py`, `tools/oauth_smoke.py` | да |
| `ANTHROPIC_BASE_URL` | `src/recognize/anthropic_client.py` | да |
| `ANTHROPIC_MODEL` | `src/recognize/client.py` | да |
| `API_TOKEN_BY` | `tools/api_token.py` | да |
| `ATTACHMENT_MAX_MB` | `src/db/config.py` | да |
| `AUDITOR_NAMES` | `src/bot/config.py` | да |
| `AUDITOR_UI_DIST` | `src/web/walk_preview_gateway.py` | да |
| `AUDIT_DATA_DIR` | `src/domain/config.py`, `src/mcp/config.py`, `src/report/letters.py` и ещё 11 | да |
| `BACKUP_DIR` | `tools/state_backup.py` | да |
| `BACKUP_KEEP_DAYS` | `tools/state_backup.py` | да |
| `BOT_MCP_URL` | `src/bot/mcp_setup.py`, `tools/mcp_outside.py` | да |
| `BOT_MODE` | `src/bot/config.py` | да |
| `BOT_UI_LANG` | `src/bot/texts.py` | да |
| `BOT_WALK_URL` | `src/bot/config.py` | да |
| `BUILD_SHA` | `src/bot/version.py` | да |
| `CALENDAR_PREFERRED_HOUR` | `src/gcal/sync.py` | да |
| `CALENDAR_WORK_END_HOUR` | `src/gcal/sync.py` | да |
| `CALENDAR_WORK_START_HOUR` | `src/gcal/sync.py` | да |
| `CHECKLIST_DIR` | `engine/audit.py` | нет — подставляется кодом в окружение подпроцесса движка (src/domain/engine.py) |
| `CHECKLIST_FALLBACK_DIR` | `engine/audit.py`, `src/report/engine_call.py` | нет — подставляется кодом в окружение подпроцесса движка (src/report/engine_call.py) |
| `COMPOSE_PROFILES` | `tools/mcp_healthcheck.py` | да |
| `DATABASE_ADMIN_URL` | `src/db/migrate.py`, `tools/seed_web_demo.py` | да |
| `DATABASE_APP_PASSWORD` | `src/db/migrate.py` | да |
| `DATABASE_RETRACTION_PASSWORD` | `src/db/migrate.py` | да |
| `DATABASE_RETRACTION_URL` | `src/db/config.py`, `tools/seed_web_demo.py` | да |
| `DATABASE_URL` | `src/db/config.py`, `src/db/service_settings.py`, `src/mcp/config.py` и ещё 1 | да |
| `DB_BATCH_STATEMENT_TIMEOUT_S` | `src/db/timeouts.py` | да |
| `DB_LOCK_TIMEOUT_S` | `src/db/timeouts.py` | да |
| `DB_POOL_MAX` | `src/db/pool.py` | да |
| `DB_POOL_TIMEOUT_S` | `src/db/pool.py` | да |
| `DB_STATEMENT_TIMEOUT_S` | `src/db/timeouts.py` | да |
| `DECIMUS_DATA_ROOT` | `tools/regress_check.py` | нет — рычаг `make regress` из worktree (tools/regress_check.py), не настройка |
| `DECIMUS_MCP_TOKEN` | `tools/mcp_business_smoke.py`, `tools/mcp_outside.py` | да |
| `DECIMUS_MCP_URL` | `tools/mcp_business_smoke.py`, `tools/mcp_outside.py` | да |
| `DECIMUS_TECHNICAL_SNAPSHOT` | `engine/report.py` | нет — путь временного закреплённого снимка, передаётся подпроцессу отчёта |
| `DEMO_PHOTOS_DIR` | `tools/seed_open_demo.py` | да |
| `DEMO_STATE_DIR` | `tools/seed_demo.py` | да |
| `DODO_MCP_TOKEN` | `tools/mcp_outside.py` | да |
| `DODO_MCP_URL` | `tools/mcp_outside.py` | да |
| `FFMPEG_BIN` | `src/recognize/config.py` | да |
| `FRAMES_DIR` | `src/bot/frame_copies.py` | да |
| `FURCA_NOTIFY_URL` | `src/notify/furca.py` | да |
| `FURCA_SECRET` | `src/notify/furca.py` | да |
| `GLOVO_CHROME` | `src/ratings/aggregators/glovo.py` | да |
| `GOOGLE_CLIENT_ID` | `src/gcal/client.py`, `src/web/google_auth.py` | да |
| `GOOGLE_CLIENT_SECRET` | `src/gcal/client.py`, `src/web/google_auth.py` | да |
| `GOOGLE_FRONT_REDIRECT_URI` | `src/web/google_auth.py` | да |
| `GOOGLE_HQ_DOMAINS` | `src/web/google_auth.py` | да |
| `GOOGLE_MAIL_REDIRECT_URI` | `src/web/google_mail.py` | да |
| `GOOGLE_REDIRECT_URI` | `src/web/google_auth.py` | да |
| `INSPECTION_FILE` | `engine/audit.py` | нет — подставляется кодом в окружение подпроцесса движка (src/domain/engine.py) |
| `LANDING_SHOTS_BASE` | `tools/landing_shots.py` | да |
| `LANDING_SHOTS_ONLY` | `tools/landing_shots.py` | да |
| `LANDING_SHOTS_WALK_BASE` | `tools/landing_shots.py` | да |
| `LOG_ID_SALT` | `src/domain/log_ids.py` | да |
| `MCP_CHECKLIST_STORE` | `src/db/space_merge.py`, `src/domain/config.py`, `src/mcp/config.py` и ещё 6 | да |
| `MCP_CHECKLIST_TENANTS` | `src/mcp/config.py` | да |
| `MCP_CONFIRM_SECRET` | `src/mcp/confirm.py` | да |
| `MCP_FRONT_KEY` | `src/mcp/config.py` | да |
| `MCP_HOST` | `src/mcp/config.py` | да |
| `MCP_IMPORT_TENANTS` | `src/mcp/config.py` | да |
| `MCP_LINK_PORT` | `tools/mcp_healthcheck.py` | да |
| `MCP_LISTEN_NETWORK` | `src/mcp/config.py` | да |
| `MCP_PORT` | `src/mcp/config.py` | да |
| `MCP_PUBLIC_URL` | `src/domain/public_urls.py`, `tools/oauth_smoke.py` | да |
| `MCP_RETRACTION_TOKENS` | `src/mcp/config.py` | да |
| `MCP_SMOKE_COUNTRY` | `tools/mcp_business_smoke.py` | да |
| `MCP_SMOKE_FORBIDDEN_COUNTRY` | `tools/mcp_business_smoke.py` | да |
| `MCP_SMOKE_MONTH` | `tools/mcp_business_smoke.py` | да |
| `MCP_TOKENS` | `src/mcp/config.py` | да |
| `MCP_TOKEN_TTL_DAYS` | `src/db/mcp_access.py` | да |
| `MCP_TRUSTED_PROXIES` | `src/mcp/config.py` | да |
| `MCP_TRUSTED_PROXY_ADDR` | `src/mcp/config.py` | да |
| `MIGROS_RELAY_URL` | `src/ratings/aggregators/migros.py` | да |
| `OAUTH_SMOKE_PASSWORD` | `tools/oauth_smoke.py` | да |
| `OPENAI_API_KEY` | `src/db/model_key.py`, `src/recognize/availability.py`, `src/recognize/config.py` и ещё 1 | да |
| `POINTER_API_KEY` | `src/ratings/maps.py` | да |
| `PRESCRIPTION_MAX_REPLIES` | `src/db/config.py` | да |
| `PRODUCT_UPDATES_PUBLISHED` | `src/domain/product_updates.py` | да |
| `RATE_WINDOW_SHARED` | `src/db/rate_window.py` | да |
| `RATINGS_SHEET_ID` | `src/ratings/sheet_sync.py` | да |
| `RECOGNIZE_MAX_CANDIDATES` | `src/recognize/config.py` | да |
| `RECOGNIZE_MERGE_MODEL` | `src/recognize/config.py` | да |
| `RECOGNIZE_MIN_CONFIDENCE` | `src/recognize/config.py` | да |
| `RECOGNIZE_MODEL` | `src/recognize/config.py` | да |
| `RECOGNIZE_REASONING_EFFORT` | `src/recognize/config.py` | да |
| `RECOGNIZE_TIMEOUT` | `src/recognize/config.py` | да |
| `RECOGNIZE_TRANSCRIBE_MODEL` | `src/recognize/config.py` | да |
| `S3_ACCESS_KEY_ID` | `src/db/config.py` | да |
| `S3_BUCKET` | `src/db/config.py` | да |
| `S3_ENDPOINT_URL` | `src/db/config.py` | да |
| `S3_REGION` | `src/db/config.py` | да |
| `S3_SECRET_ACCESS_KEY` | `src/db/config.py` | да |
| `SECRETS_KEY` | `src/db/secret_crypto.py` | да |
| `SEED_WEB_DEMO_FORCE` | `tools/seed_web_demo.py` | да |
| `STATE_DIR` | `src/dodois/refresh_outbox.py`, `src/domain/config.py`, `src/report/letters.py` и ещё 1 | да |
| `TECHNICAL_COMPLETION_POLICY` | `src/domain/technical_policy.py` | да |
| `TECHNICAL_COMPLETION_REQUIRED` | `src/domain/technical_requirement.py` | да |
| `TECHNICAL_PREVIEW_SEED` | `tools/seed_technical_preview.py` | нет — разрешение синтетического посева отдельного технического стенда |
| `TELEGRAM_BOT_TOKEN` | `src/bot/config.py`, `src/health/checks.py`, `src/web/feedback_telegram.py` и ещё 1 | да |
| `WALK_MOCKUP_ZONES` | `tools/walk_mockup/build.py` | нет — ручной рычаг сборки макета (tools/walk_mockup/build.py), не настройка |
| `WALK_MODEL_MAX_CONCURRENT` | `src/web/server_limits.py` | да |
| `WALK_NEW_UI_ENABLED` | `src/web/walk_preview.py` | да |
| `WALK_NEW_UI_PREVIEW_ENABLED` | `src/web/walk_preview.py` | да |
| `WALK_PREVIEW_SECRET` | `src/web/walk_preview.py` | да |
| `WALK_USERS` | `src/domain/walk_users.py` | да |
| `WEBAUTHN_ORIGIN` | `src/web/config.py` | да |
| `WEBAUTHN_RP_ID` | `src/web/config.py` | да |
| `WEB_BOT_USERNAME` | `src/web/config.py` | да |
| `WEB_CHANNEL_TIMEOUT_SEC` | `src/web/server_limits.py` | да |
| `WEB_CONNECTION_LIMIT` | `src/web/server_limits.py` | да |
| `WEB_DEMO` | `src/domain/demo.py`, `tools/seed_technical_preview.py` | да |
| `WEB_DEMO_AUTO_ROLE` | `src/web/config.py` | да |
| `WEB_DEMO_URL` | `src/domain/demo.py` | да |
| `WEB_FRONT_KEY` | `src/web/config.py` | да |
| `WEB_HOST` | `src/web/config.py` | да |
| `WEB_HSTS` | `src/web/config.py` | да |
| `WEB_LISTEN_NETWORK` | `src/web/config.py` | да |
| `WEB_MAX_BODY_MB` | `src/web/server_limits.py` | да |
| `WEB_PORT` | `src/web/config.py`, `tools/walk_healthcheck.py` | да |
| `WEB_SECRET_KEY` | `src/mcp/import_photo_link.py`, `src/web/config.py` | да |
| `WEB_TENANT` | `src/web/config.py` | да |
| `WEB_THREADS` | `src/web/server_limits.py` | да |
| `WEB_TRUSTED_PROXIES` | `src/web/config.py` | да |
| `WEB_TRUSTED_PROXY_ADDR` | `src/web/config.py` | да |
| `WEB_UI_LANG` | `src/web/texts.py` | да |
| `WEB_URL_PREFIX` | `src/web/config.py`, `tools/walk_healthcheck.py` | да |
| `WEB_USER_PASSWORD` | `tools/web_user.py` | да |
| `WEB_WALK_PREVIEW_CHAT` | `src/web/walk_auth.py` | да |
| `WEB_WALK_PREVIEW_CHAT_RU` | `src/web/walk_auth.py` | да |
| `WEB_WALK_PROXY_MAX` | `src/web/server_limits.py` | да |
| `WEB_WALK_UPSTREAM` | `src/web/config.py` | да |
<!-- map:end -->

### Есть в `.env.example`, но код их не читает

Эти переменные не читает код `src/`, `tools/`, `scripts/`, `engine/`, и в таблице выше их нет. Одни читает compose
(пароли и порты служб, токен туннеля), другие вставляются на экране «Ключи и API», а `.env.example` держит их
запасным путём. Строка «нигде не читается» — остаток прежних решений: его убирают из `.env.example`.

<!-- map:begin env-unread -->
| Переменная | Кто читает |
|---|---|
| `AGG_ALERT_CHAT_ID` | **нигде не читается** — остаток, убрать из `.env.example` |
| `CLOUDFLARE_TUNNEL_TOKEN` | читается compose (`docker-compose*.yml`), коду не нужна |
| `DEMO_DATABASE_URL` | читается compose (`docker-compose*.yml`), коду не нужна |
| `DEMO_TELEGRAM_BOT_TOKEN` | читается compose (`docker-compose*.yml`), коду не нужна |
| `DODOIS_CLIENT_ID` | вставляется на экране «Ключи и API» (Dodo IS); здесь — запасной путь |
| `DODOIS_CLIENT_SECRET` | вставляется на экране «Ключи и API» (Dodo IS); здесь — запасной путь |
| `FRAMES_ROOT_PASSWORD` | читается compose (`docker-compose*.yml`), коду не нужна |
| `FRAMES_ROOT_USER` | читается compose (`docker-compose*.yml`), коду не нужна |
| `ISPRING_CLIENT_ID` | вставляется на экране «Ключи и API» (iSpring); здесь — запасной путь |
| `ISPRING_CLIENT_SECRET` | вставляется на экране «Ключи и API» (iSpring); здесь — запасной путь |
| `MCP_HOST_PORT` | читается compose (`docker-compose*.yml`), коду не нужна |
| `POSTGRES_DB` | читается compose (`docker-compose*.yml`), коду не нужна |
| `POSTGRES_PASSWORD` | читается compose (`docker-compose*.yml`), коду не нужна |
| `POSTGRES_PORT` | читается compose (`docker-compose*.yml`), коду не нужна |
| `POSTGRES_USER` | читается compose (`docker-compose*.yml`), коду не нужна |
| `S3_STAND_PORT` | читается compose (`docker-compose*.yml`), коду не нужна |
| `WALK_PREVIEW_URL` | **нигде не читается** — остаток, убрать из `.env.example` |
| `WEB_HOST_PORT` | читается compose (`docker-compose*.yml`), коду не нужна |
| `WEB_WALK_PORT` | читается compose (`docker-compose*.yml`), коду не нужна |
<!-- map:end -->

## Таблицы по миграциям

<!-- map:begin tables -->
| Миграция | Новые таблицы |
|---|---|
| `0001_initial_schema.sql` | `tenants`, `units`, `inspections`, `findings`, `photos`, `translations` |
| `0002_unit_directory.sql` | `unit_aliases` |
| `0003_tenant_scoped_reads.sql` | — |
| `0004_finalized_write_protection.sql` | — |
| `0005_reads_by_period.sql` | — |
| `0006_kind_is_a_code.sql` | — |
| `0007_model_suggestion.sql` | — |
| `0008_auditor_words.sql` | — |
| `0009_inspection_info.sql` | `inspection_info` |
| `0010_retracted_inspections.sql` | — |
| `0011_mcp_personal_access.sql` | `mcp_admins`, `mcp_tokens` |
| `0012_phrase_aliases.sql` | `phrase_aliases` |
| `0013_phrase_alias_curation.sql` | — |
| `0014_web_accounts.sql` | `web_users`, `web_sessions` |
| `0015_web_login_attempts.sql` | `web_login_attempts` |
| `0016_web_unlock.sql` | — |
| `0017_unit_geography.sql` | — |
| `0018_inspection_reports.sql` | `reports` |
| `0019_partner_letters.sql` | `partner_letters` |
| `0020_web_user_roles.sql` | — |
| `0021_web_user_email.sql` | — |
| `0022_web_password_change.sql` | — |
| `0023_inspection_checklist_code.sql` | — |
| `0024_finding_repeat.sql` | — |
| `0025_inspection_moves.sql` | `inspection_moves` |
| `0026_photo_previews.sql` | — |
| `0027_tenant_hq.sql` | — |
| `0028_login_across_spaces.sql` | — |
| `0029_space_countries.sql` | `space_countries` |
| `0030_inspection_unit_of_space.sql` | — |
| `0031_bot_bindings.sql` | `bot_link_tokens`, `bot_bindings` |
| `0032_web_own_password.sql` | — |
| `0033_definer_search_path.sql` | — |
| `0034_inspection_acceptance.sql` | — |
| `0035_bot_ui_langs.sql` | `bot_ui_langs` |
| `0036_action_plans.sql` | `action_plan_requests`, `action_plan_files`, `action_plan_reviews`, `action_plan_events` |
| `0037_prescriptions.sql` | `prescriptions`, `prescription_units`, `prescription_inspections`, `prescription_replies`, `prescription_events`, `country_recipients` |
| `0038_inspection_import.sql` | — |
| `0039_ratings.sql` | `ratings.countries`, `ratings.imports`, `ratings.import_issues`, `ratings.units`, `ratings.periods`, `ratings.scores`, `ratings.checkups`, `ratings.violations`, `ratings.hard_rules`, `ratings.settings` |
| `0040_control_role.sql` | — |
| `0041_superadmin.sql` | — |
| `0042_import_modes.sql` | — |
| `0043_ratings_layout.sql` | `ratings.layout` |
| `0044_maps.sql` | `maps.companies`, `maps.ratings`, `maps.loads` |
| `0045_maps_link.sql` | — |
| `0046_unit_profiles.sql` | `unit_profiles` |
| `0047_maps_excluded.sql` | — |
| `0048_ratings_clusters.sql` | — |
| `0049_api_tokens.sql` | `api.tokens`, `api.access_log` |
| `0050_aggregators.sql` | `agg.points`, `agg.ratings`, `agg.loads` |
| `0051_units_registry.sql` | `agg.units` |
| `0052_api_methods.sql` | — |
| `0053_agg_requests.sql` | `agg.requests` |
| `0054_oauth.sql` | `oauth_clients`, `oauth_grants`, `oauth_codes`, `oauth_tokens` |
| `0055_maps_ratings_index.sql` | — |
| `0056_finish_modes.sql` | `finish_modes` |
| `0057_checklist_langs.sql` | `checklist_langs` |
| `0058_translate_modes.sql` | `translate_modes` |
| `0059_mcp_token_identity.sql` | — |
| `0060_d440_roles.sql` | — |
| `0061_web_own_google_lang.sql` | `web_google_link_states` |
| `0062_space_isolation.sql` | — |
| `0063_freeze.sql` | — |
| `0064_ratings_sheet.sql` | `ratings.collection`, `ratings.sheet_sync`, `ratings.sheet_sync_requests` |
| `0065_web_own_google_profile.sql` | — |
| `0066_move_with_action_plan.sql` | — |
| `0067_journals.sql` | `login_journal`, `action_journal` |
| `0068_second_factor.sql` | `web_passkeys`, `web_totp`, `web_backup_codes`, `web_second_steps`, `web_webauthn_challenges` |
| `0069_passkey_login.sql` | — |
| `0070_model_key.sql` | `vault.secrets` |
| `0071_finding_reading.sql` | — |
| `0072_ratings_clusters_four.sql` | — |
| `0073_inspection_by_process.sql` | — |
| `0074_trips.sql` | `trips`, `trip_steps` |
| `0075_email_unique_live.sql` | — |
| `0076_google_sub.sql` | — |
| `0077_web_country_filter.sql` | — |
| `0078_model_usage.sql` | `model_usage` |
| `0079_units_merged_into.sql` | — |
| `0080_ratings_layout_compare.sql` | — |
| `0081_inspection_edits.sql` | `inspection_edits` |
| `0082_rate_windows.sql` | `rate_windows` |
| `0083_ratings_layout_aggregators.sql` | — |
| `0084_service_keys.sql` | — |
| `0085_learning.sql` | `learning.departments`, `learning.courses`, `learning.unit_totals`, `learning.unit_courses`, `learning.loads` |
| `0086_osb_role.sql` | — |
| `0087_prescription_review.sql` | — |
| `0088_country_contracts.sql` | `country_contracts` |
| `0089_inspection_edits_delete.sql` | — |
| `0090_notifications.sql` | `notifications` |
| `0091_units_merge_guard_search_path.sql` | — |
| `0092_action_plan_rows.sql` | `action_plan_rows` |
| `0093_ratings_rko_service_marks.sql` | — |
| `0094_action_plan_file_parsed.sql` | — |
| `0095_health_checks.sql` | `health.checks` |
| `0096_dodois_logins.sql` | `dodois.logins`, `dodois.invites` |
| `0097_dodois_invite_result.sql` | — |
| `0098_country_report_langs.sql` | `country_report_langs` |
| `0099_health_alerts.sql` | `health.alerts` |
| `0100_web_user_name_latin.sql` | — |
| `0101_ratings_layout_clients.sql` | — |
| `0102_ratings_layout_d658_order.sql` | — |
| `0103_mailing_cc.sql` | `mailing_cc` |
| `0104_mailing_templates.sql` | `mailing_templates` |
| `0105_dodois_metrics.sql` | `dodois.unit_sales_month`, `dodois.unit_aggregator_month`, `dodois.unit_kr_month`, `dodois.unit_rating_period`, `dodois.unit_checkup_period`, `dodois.metric_loads` |
| `0106_inspection_timing.sql` | — |
| `0107_inspection_info_photo_answers.sql` | — |
| `0108_finding_split_history.sql` | — |
| `0109_service_settings.sql` | `service_settings` |
| `0110_country_contacts.sql` | `country_contacts` |
| `0111_measurement_sets.sql` | — |
| `0112_country_mailing_recipients.sql` | `country_mailing_recipients` |
| `0113_mailing_content_templates.sql` | — |
| `0114_service_key_health_lock.sql` | — |
| `0115_prescription_findings.sql` | `prescription_findings` |
| `0116_drop_country_mailing_recipients.sql` | — |
| `0117_drop_country_contracts.sql` | — |
| `0118_agg_unit_absent_point_links.sql` | `agg.unit_absent`, `agg.point_links` |
| `0119_walk_log.sql` | `walk_log` |
| `0120_walk_log_retention_30d.sql` | — |
| `0121_api_sales_scope.sql` | — |
| `0122_session_acting_tenant.sql` | — |
| `0123_session_peeks_table.sql` | `web_session_peeks` |
| `0124_service_settings_home_attention.sql` | — |
| `0125_dodois_invite_contour.sql` | — |
| `0126_dodois_logins_delete.sql` | — |
| `0127_maps_reviews.sql` | `maps.reviews`, `maps.reviews_sync` |
| `0128_batch_letters.sql` | `batch_letters`, `batch_letter_inspections` |
| `0129_calendar_deadline.sql` | `calendar_grants`, `calendar_events` |
| `0130_close_invariants.sql` | — |
| `0131_mailing_templates_lang.sql` | — |
| `0132_photo_backfill_fairness.sql` | — |
| `0133_user_deletion.sql` | — |
| `0134_inspection_followup.sql` | `inspection_followup` |
| `0135_performance.sql` | `dodois.performance_windows`, `dodois.performance_lfl`, `dodois.performance_loads` |
| `0136_inspection_remediation.sql` | `inspection_remediation`, `inspection_remediation_events` |
| `0137_report_languages.sql` | `inspection_document_cache` |
| `0138_technical_snapshot.sql` | — |
| `0139_technical_confirmation_edits.sql` | — |
| `0140_partner_space_safety.sql` | `partner_account_events`, `partner_event_seen` |
| `0141_space_limits.sql` | `space_limits` |
| `0142_web_onboarding.sql` | — |
| `0143_feedback.sql` | `feedback`, `feedback_photos`, `feedback_chat`, `feedback_attempts` |
| `0145_moldova.sql` | — |
| `0146_history_no_score.sql` | — |
| `0147_technical_review_freeze.sql` | — |
| `0148_quality_sources.sql` | `agg.manual_ratings`, `maps.providers` |
| `0150_product_updates.sql` | — |
| `0151_technical_photos.sql` | — |
| `0152_technical_photo_edits.sql` | `technical_photo_edits` |
| `0153_inspection_review_window.sql` | `inspection_revision_originals` |
| `0154_ratings_clusters_six.sql` | — |
| `0155_space_model_keys.sql` | `model_key_access` |
| `0156_model_key_pilot_expiry.sql` | — |
| `0157_model_usage_provider.sql` | — |
| `0158_technical_requirement_setting.sql` | — |
| `0159_calendar_notice_journal.sql` | — |
| `0160_space_merge.sql` | `space_merge_previews` |
| `0161_merged_usage_reads.sql` | — |
| `0162_oauth_purge_client_retention.sql` | — |
| `0163_model_connections.sql` | `model_connection_policy`, `model_connections` |
| `0164_walk_oversight.sql` | `oversight_runs`, `dictionary_publications` |
<!-- map:end -->

## Makefile

<!-- map:begin make -->
| Цель | Что делает (по комментарию в Makefile) |
|---|---|
| `make audit` | сверка lockfile с базами advisory (`pip-audit`); находка роняет цель |
| `make bootstrap` | окружение прогона с нуля: `.venv` и зависимости (нужен Python 3.12) |
| `make bounds` | границы модулей: обратный импорт между блоками запрещён (`lint-imports`) |
| `make check` | все гейты качества разом: формат, линт, типы, мёртвый код, границы модулей, тесты; требует базы |
| `make cov` | тесты с покрытием и обязательным наличием данных (`AUDIT_REQUIRE_DATA=1`) |
| `make cov-engine` | покрытие движка, который вызывается подпроцессом |
| `make db-down` | снести стенд базы |
| `make db-up` | поднять Postgres рядом с ботом, дождаться готовности и накатить схему |
| `make dead` | мёртвый код и неиспользуемые зависимости (`vulture`, `deptry`) |
| `make demo` | наполнить синтетический англоязычный демо-набор, боевых данных не касается |
| `make demo-down` | снести только демо-стенд (не боевой бот и не том состояния) |
| `make fastpath` | замер быстрого пути разбора: доля фиксаций без вызова модели; расход нулевой |
| `make fmt` | проверка формата (`ruff format --check`) |
| `make image` | сборка образов бота и MCP-сервера с номером сборки внутри |
| `make landing-shots` | пересъёмка настоящих снимков для лендинга (открытое демо, ru и en) |
| `make lint` | линт (`ruff check`) |
| `make loadcheck` | замер потолка нагрузки: параллельные проверки и альбом одновременных записей |
| `make loadcheck-live` | тот же замер с настоящими вызовами модели; платный, без `--yes` показывает только план |
| `make lock` | пересобрать lockfile с хэшами (requirements*.txt, включая зависимости сборки) из pyproject.toml; нужен uv |
| `make map` | перегенерировать таблицы карты кода и инвентаря в docs/ (tools/gen_map.py) |
| `make mcp` | поднять MCP-сервер рядом с собой, вне стенда |
| `make mcp-outside` | смоук доступа к MCP с чужой машины |
| `make migrate` | накат SQL-миграций; на накатанной базе ничего не делает |
| `make porcha` | порча ядра: испорченный расчёт обязан уронить прогон (без базы, нужны data/ и examples/) |
| `make porcha-mcp` | порча обёртки чужого текста и аннотаций MCP: каждая сломанная защита обязана уронить свой тест (без базы) |
| `make porcha-permissions` | порча матрицы прав: каждая сломанная защита обязана уронить свой тест (без базы) |
| `make porcha-second-factor` | порча второй ступени входа (D463): каждая сломанная защита обязана уронить свой тест (нужна тестовая база) |
| `make processhint` | замер признака «<описание>, это <процесс>»: сколько раз он срабатывает зря |
| `make recipe-check` | можно ли снять совместимость с прежним рецептом отпечатка проверки на этой базе |
| `make regress` | движок на эталонных данных: цифры не должны разойтись |
| `make sbom` | SBOM продукта в формате CycloneDX (sbom.cdx.json, в репозитории не лежит) из requirements.txt |
| `make space` | пространства и их страны: завести, привязать, перечислить |
| `make state-backup` | выгрузка тома состояния проверок в каталог бэкапа |
| `make storage-down` | снести локальное хранилище кадров |
| `make storage-up` | локальное S3-хранилище кадров для смоука |
| `make test` | тесты с покрытием и сторожем полноты прогона; часть `check` |
| `make test-honest` | прогон тестов без кеша байткода — для проверки тестов порчей (`ARGS=tests/<файл>.py`) |
| `make types` | типы (`mypy`, строгий режим) |
| `make units` | справочник пиццерий: из рейтингов РС и РКО (`ratings`, D556), с сайтов стран и руками |
| `make units-normalize` | справочник пиццерий по эталону unit_profiles: переименовать, слить и снять дубли, карта имён |
| `make walk` | сервис мини-аппа обхода на этой машине (пара к `make web`) |
| `make web` | веб-админка на этой машине |
| `make web-demo` | демо-история и демо-рейтинги в базе — то, что показывает админка |
| `make web-stand-user` | учётка стенда для входа в админку |
| `make web-unlock` | запрет на вход после перебора: посмотреть запертых и снять |
| `make web-up` | одной командой: база, схема, демо-история, учётка стенда, адрес админки |
| `make web-user` | учётки веб-админки: завести, перечислить, отключить |
| `make zonecov` | замер покрытия словаря зон: что доходит до зоны и что дописать в карту слов |
| `make zonewords` | замер узнавания зоны, названной не в именительном падеже |
<!-- map:end -->
