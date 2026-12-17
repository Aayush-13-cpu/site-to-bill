# Requirement → test traceability (PRD v2)
Generated from AUDIT.md on 2026-12-17; update both together. Owner A/B per PRD §3 / ROADMAP.md. Python tests live in
`addons/<module>/tests/`; phone tests in `site-app/src/`. "—" = no project-specific test (core Odoo behaviour, or not built yet).

| ID | Owner | Phase | Implementing file(s) | Test | Status |
|---|---|---|---|---|---|
| M01-01 | A | P0–P1 | addons/cm_base/models/project_project.py:4 | — | complete |
| M01-02 | A | P0–P1 | addons/cm_base/models/cm_location.py (site_type) | cm_base/tests/test_cm_base.py::test_top_level_location_is_a_site_or_crusher | partial |
| M01-03 | A | P0–P1 | addons/cm_boq/models/cm_boq_item.py:25, addons/cm_boq/tests/test_boq.py | cm_boq/tests/test_boq.py | complete |
| M01-04 | A | P0–P1 | cm_boq_item.py:36 | — | partial |
| M01-05 | A | P0–P1 | addons/cm_boq/models/cm_masters.py (cm.cost.code), cm_boq_item.py cost_code_id | cm_boq/tests/test_masters.py::test_work_item_resolves_its_cost_code, ::test_cost_code_of_another_project_rejected | complete |
| M01-06 | A | P0–P1 | cm_billing/models/cm_bill.py:66 | — | partial |
| M01-07 | A | P0–P1 | addons/cm_labour/models/settings.py (hr.employee) | cm_labour/tests/test_labour.py::test_approved_attendance_becomes_labour_cost_once | complete |
| M01-08 | A | P0–P1 | cm_site_app/models/cm_site_log.py:77 | — | partial |
| M01-09 | A | P0–P2 | cm_equipment/models/equipment.py | cm_equipment/tests/test_equipment.py | complete |
| M01-10 | A | P0–P1 | cm_store/models/stock.py:41 (stock.warehouse.cm_location_id) | cm_store/tests/test_store.py | complete |
| M01-11 | A | P0–P2 | cm_location.py site_type=crusher; cm_crusher/models/*.py | cm_base/tests/test_cm_base.py::test_top_level_location_is_a_site_or_crusher; cm_crusher/tests/test_crusher.py | complete |
| M01-12 | A | P0–P1 | addons/cm_base/data/uom_data.xml:5-17, cm_boq_item.py:5 | cm_boq/tests/test_boq.py (unit aliases) | complete |
| M01-13 | A | P0–P1 | — | — | missing |
| M01-14 | A | P0–P1 | addons/cm_boq/models/cm_masters.py (cm.recipe.line) | test_masters.py::test_recipe_line_defaults_to_product_unit_and_has_no_seeded_wastage, ::test_recipe_quantity_and_wastage_bounds | complete |
| M01-15 | A | P0–P1 | cm_base/security/cm_security.xml, cm_location.py user_ids | test_cm_base.py::test_users_are_assigned_to_sites_only; cm_site_app/tests/test_masters.py | partial |
| M01-16 | A | P0–P1 | cm_dpr/models/cm_site_log_lines.py:65, cm_location.py:37 | — | partial |
| M01-17 | A | P0–P1 | cm_masters.py check_unit_compatible, cm_site_log_lines.py | test_masters.py::test_recipe_incompatible_unit_rejected; cm_dpr/tests/test_site_log.py::test_material_incompatible_unit_rejected | partial |
| M01-18 | A | P0–P1 | site-app/src/store.ts:104, cm_site_log.py:_cm_sync_masters (1.1.0) | test_sync.py::test_masters_respect_visibility_and_roles; cm_site_app/tests/test_masters.py; site-app/src/masters.test.ts | complete |
| M02-01 | B | P4 | addons/cm_tender/models/estimate.py | cm_tender/tests/test_tender.py::test_rate_analysis_and_approved_estimate_supplies_budget_rates | complete |
| M02-02 | B | P4 | addons/cm_tender/models/tender.py | cm_tender/tests/test_tender.py::test_won_bid_opens_project_contract_and_boq | complete |
| M02-03 | B | P4 | addons/cm_tender/models/contract.py, addons/cm_tender/models/alerts.py | cm_tender/tests/test_tender.py::test_granted_extension_moves_the_completion_date | complete |
| M02-04 | B | P4 | addons/cm_tender/models/tender.py (CmGuarantee) | cm_tender/tests/test_tender.py::test_expiry_and_deadline_reach_the_attention_list, ::test_guarantee_charge_reaches_both_ledgers_once | complete |
| M02-05 | B | P4 | addons/cm_tender/models/contract.py, addons/cm_billing/models/cm_bill.py | cm_tender/tests/test_tender.py::test_variation_is_traceable_and_billable_only_after_approval | complete |
| M02-06 | B | P4 | addons/cm_tender/models/estimate.py (_cm_apply) | cm_tender/tests/test_tender.py::test_rate_analysis_and_approved_estimate_supplies_budget_rates | complete |
| M03-01 | B | P2 | addons/cm_planning/models/activity.py, addons/cm_planning/static/src/gantt.js | cm_planning/tests/test_schedule.py::test_critical_path_skips_saturday, ::test_a_delay_moves_what_follows | complete |
| M03-02 | B | P2 | addons/cm_planning/models/activity.py (_cm_planned), site-app/src/engineer/Home.tsx | cm_planning/tests/test_schedule.py::test_daily_plan_and_planned_vs_actual, site-app/src/engineer/logic.test.ts | complete |
| M03-03 | B | P2 | cm_dpr/models/cm_site_log.py:15, cm_site_log_lines.py:121, test_site_log.py | cm_dpr/tests/test_site_log.py | complete |
| M03-04 | B | P2 | addons/cm_planning/models/site_log.py, addons/cm_planning/models/sync.py | cm_planning/tests/test_report_and_sync.py::test_weather_is_kept_when_the_log_is_submitted_at_once | complete |
| M03-05 | B | P2 | cm_billing/models/cm_measurement.py:37, project_project.py:29, test_billing.py | cm_billing/tests/test_billing.py | complete |
| M03-06 | B | P2 | site-app/src/engineer/Report.tsx | scripts/e2e-phone.mjs | complete |
| M03-07 | B | P2 | site-app/src/engineer/logic.ts, addons/cm_planning/models/site_log.py | site-app/src/engineer/logic.test.ts, cm_planning/tests/test_report_and_sync.py::test_issue_request_comes_from_recipes_only | complete |
| M03-08 | B | P2 | addons/cm_planning/models/activity.py (cm_report_due), addons/cm_planning/models/site_log.py | cm_planning/tests/test_report_and_sync.py::test_late_report | complete |
| M03-09 | B | P2 | site-app/src/store.ts:95, sync.test.ts | site-app/src/sync.test.ts | complete |
| M03-10 | B | P2 | site-app/src/sync.ts, addons/cm_site_app/models/cm_site_log.py | site-app/src/sync.test.ts (submitting with photos still on the phone) | complete |
| M04-01 | B | P1 | addons/cm_procurement/models/requisition.py | cm_procurement/tests/test_procurement.py::test_mixed_request_routes_each_line_on_its_own, ::test_request_checks_project_and_unit, ::test_phone_request_is_idempotent_and_locked_after_sending | complete |
| M04-02 | B | P1 | addons/cm_procurement/models/approval.py, addons/cm_procurement/models/product.py (_cm_budget_left) | cm_procurement/tests/test_procurement.py::test_manager_decides_from_the_phone, ::test_budget_left_counts_orders_once | complete |
| M04-03 | B | P1 | addons/cm_procurement/models/requisition.py (_cm_route), addons/cm_procurement/models/stock_location.py | cm_procurement/tests/test_procurement.py::test_mixed_request_routes_each_line_on_its_own, ::test_crusher_gives_what_it_has_and_the_rest_is_bought, ::test_issue_request_uses_the_site_store_first | complete |
| M04-04 | B | P1 | addons/cm_procurement/views/cm_procurement_views.xml, addons/cm_procurement/models/purchase_order.py | cm_procurement/tests/test_procurement.py::test_vendor_master | complete |
| M04-05 | B | P1 | addons/cm_procurement/models/purchase_order.py (cm_choose) | cm_procurement/tests/test_procurement.py::test_three_quotes_chosen_vendor_and_reason | complete |
| M04-06 | B | P1 | addons/cm_procurement/models/purchase_order.py, addons/cm_procurement/models/material_plan.py (lead_days) | cm_procurement/tests/test_procurement.py::test_buyer_cannot_approve_or_change_an_approved_order_through_the_api; ::test_mixed_request_routes_each_line_on_its_own | complete |
| M04-07 | B | P1 | addons/cm_procurement/models/material_plan.py | cm_procurement/tests/test_procurement.py::test_material_plan_compares_required_ordered_received_issued | complete |
| M04-08 | B | P1 | addons/cm_procurement/models/product.py | cm_procurement/tests/test_procurement.py::test_price_history_and_jump_alert | complete |
| M04-09 | B | P1 | addons/cm_procurement/models/material_plan.py | cm_procurement/tests/test_procurement.py::test_material_plan_compares_required_ordered_received_issued | complete |
| M04-10 | B | P1 | addons/cm_procurement/models/vendor_bill.py | cm_procurement/tests/test_three_way_match.py | complete |
| M05-01 | A | P1 | addons/cm_store/models/stock.py:_cm_sync_receipt, site-app/src/StoreApp.tsx:Receive | cm_store/tests/test_store.py::test_receipt_is_one_move_and_partial_receipt_leaves_po_balance; stores.test.ts (receipt fixture, challan photo) | complete |
| M05-02 | A | P1 | addons/cm_store/models/stock.py:_cm_sync_issue, site-app/src/StoreApp.tsx:Issue | cm_store/tests/test_store.py::test_issue_posts_one_move_with_cost_code_and_plan | complete |
| M05-03 | A | P1 | cm_store/models/stock.py:_cm_plan, site-app/src/stores.ts:planFor | cm_store/tests/test_store.py::test_issue_posts_one_move_with_cost_code_and_plan, ::test_issue_without_recipe_is_no_plan; stores.test.ts::shows within plan… | complete |
| M05-04 | A | P1,P4 | cm_store/models/stock.py:_cm_sync_transfer, cm_crusher/models/stock.py:StockMove._cm_sync_transfer, StoreApp.tsx:Transfer | cm_store/tests/test_store.py::test_transfer_is_never_double_counted, ::test_dispatch_cannot_exceed_stock; cm_crusher/tests/test_crusher.py::test_phone_transfer_off_crusher_keeps_grade_stock_in_sync, ::test_phone_transfer_between_sites_does_not_touch_crusher_stock | partial |
| M05-05 | A | P1 | cm_store/models/stock.py:_cm_sync_count, StoreApp.tsx:Count | cm_store/tests/test_store.py::test_count_variance_is_traceable_and_applied_by_office | complete |
| M05-06 | A | P1 | cm_store/models/stock.py:_cm_store_data, StoreApp.tsx:Stock, stores.ts:pendingDelta | cm_store/tests/test_store.py::test_store_masters_home_data; stores.test.ts::projects pending stock… | complete |
| M05-07 | A | P1 | cm_store/models/stock.py:_cm_store_data, stores.ts:attentionRows | cm_store/tests/test_store.py::test_store_masters_home_data, ::test_damaged_short_and_over_receipt_need_attention; stores.test.ts::lists needs-attention items… | partial |
| M05-08 | A | P1 | cm_store/models/stock.py:_cm_store_data, stores.ts:todayTotals | cm_store/tests/test_store.py::test_store_masters_home_data; stores.test.ts::projects pending stock… | complete |
| M05-09 | A | P1 | cm_store/models/stock.py (cm_client_uuid unique), stores.ts | cm_store/tests/test_store.py::test_receipt_is_one_move_and_partial_receipt_leaves_po_balance, ::test_resend_after_timeout_is_duplicate_and_posts_once; stores.test.ts::keeps a saved draft… | complete |
| M05-10 | A | P1 | cm_store/models/stock.py:_cm_po_balance | cm_store/tests/test_store.py::test_receipt_is_one_move_and_partial_receipt_leaves_po_balance | partial |
| M05-11 | A | P1 | cm_store/models/stock.py, views/cm_store_views.xml | cm_store/tests/test_store.py::test_damaged_short_and_over_receipt_need_attention | partial |
| M05-12 | A | P1 | cm_store/models/stock.py:_cm_store_data | cm_store/tests/test_store.py::test_store_masters_home_data | partial |
| M06-01 | A | P2 | cm_equipment/models/equipment.py | cm_equipment/tests/test_equipment.py | done |
| M06-02 | A | P2 | cm_site_log_lines.py:105-113 | — | partial |
| M06-03 | A | P2 | cm_site_log_lines.py:12 | — | partial |
| M06-04 | A | P2 | cm_equipment/models/equipment.py, data/cron.xml | cm_equipment/tests/test_equipment.py::test_preventive_maintenance_triggers_once, ::test_preventive_maintenance_not_due_yet | complete |
| M06-05 | A | P2 | cm_equipment/models/site_log.py | test_owned_cost_posted_on_approve, test_equipment_cost_reaches_shared_ledger, test_equipment_cost_missing_without_work_item | done |
| M06-06 | A | P2 | cm_equipment/models/rental.py | test_expiry_alert | done |
| M06-07 | A | P2 | cm_equipment/models/rental.py | test_hired_minimum_billing_respected | done |
| M06-08 | A | P2 | cm_equipment/models/site_log.py, rental.py | test_idle_alert, test_expiry_alert | done |
| M06-09 | A | P2 | cm_equipment/wizards/rent_buy.py | test_rent_buy_break_even | done |
| M06-10 | A | P2 | cm_equipment/models/equipment.py | test_equipment_needed | done |
| M06-11 | A | P2,P4 | cm_equipment/models/transport.py | cm_equipment/tests/test_equipment.py::test_transport_trip, ::test_transport_trip_defaults_to_a_single_trip | done |
| M06-12 | A | P2 | cm_equipment/models/site_log.py | test_wet_hire_zero_fuel_cost | done |
| M07-01 | A | P2 | cm_crusher/models/batch.py | test_production_adds_grade_stock | done |
| M07-02 | A | P2 | cm_crusher/models/batch.py | test_cost_per_tonne_reconciles | done |
| M07-03 | A | P2 | cm_crusher/models/dispatch.py | test_dispatch_linked_picking_created | partial |
| M07-04 | A | P2 | cm_crusher/models/dispatch.py | test_dispatch_internal_sale_reaches_shared_ledger, test_dispatch_without_work_item_flags_cost_missing | done |
| M07-05 | A | P2 | cm_crusher/models/location.py | test_permit_expiry_alert | done |
| M07-06 | A | P2 | — | — | missing |
| M07-07 | A | P2 | cm_crusher/models/batch.py | test_cost_per_tonne_reconciles | done |
| M08-01 | B | P1–P2 | addons/cm_labour/models/attendance.py | cm_labour/tests/test_labour.py::test_approved_attendance_becomes_labour_cost_once, ::test_worker_listed_once_per_day, ::test_subcontract_gang_is_not_paid_as_wages | complete |
| M08-02 | B | P1–P2 | addons/cm_labour/models/wage_rate.py, addons/cm_labour/models/attendance.py | cm_labour/tests/test_labour.py::test_most_specific_rate_wins, ::test_missing_rate_never_blocks_the_site_and_is_priced_later, ::test_nothing_is_charged_before_approval_and_reopening_reverses | complete |
| M08-03 | B | P1–P2 | addons/cm_labour/models/payroll.py | cm_labour/tests/test_labour.py::test_payroll_uses_only_approved_rules_and_balances, ::test_attendance_is_paid_once | complete |
| M08-04 | B | P1–P2 | addons/cm_labour/models/attendance.py (cm.wage.entry) | cm_labour/tests/test_labour.py::test_approved_attendance_becomes_labour_cost_once | complete |
| M09-01 | B | P1–P3 | addons/cm_finance/models/subcontract.py | cm_finance/tests/test_finance.py::test_subcontract_measure_bill_retention_payment, ::test_changed_subcontract_bill_is_a_mismatch | complete |
| M09-02 | B | P1–P3 | addons/cm_procurement/models/vendor_bill.py | cm_procurement/tests/test_three_way_match.py::test_matching_bill_is_approved_then_paid, ::test_billed_more_than_received_blocks_until_resolved, ::test_two_bills_cannot_claim_the_same_receipt | complete |
| M10-01 | B | P1–P3 | addons/cm_ledger/models/cost_line.py, addons/cm_finance/models/ra_invoice.py, docs/adr/0004-reuse-odoo-ledgers.md | cm_finance/tests/test_finance.py::test_daily_report_to_paid_ra_invoice, cm_finance/tests/test_reports.py::test_statements_balance | complete |
| M10-02 | B | P1–P3 | addons/cm_finance/models/ra_invoice.py, addons/cm_billing/models/cm_bill.py | cm_finance/tests/test_finance.py::test_daily_report_to_paid_ra_invoice, ::test_missing_account_is_named_and_nothing_is_posted | complete |
| M10-03 | B | P1–P3 | cm_billing/models/project_project.py, cm_billing/models/cm_bill.py, cm_billing/migrations/19.0.1.1.0/post-migrate.py | test_billing.py::test_billing_terms_have_no_invented_defaults, ::test_submit_requires_confirmed_billing_terms | complete |
| M10-04 | B | P1–P3 | cm_bill.py:66-73, test_receivables.py | cm_billing/tests/test_receivables.py | complete |
| M10-05 | B | P1–P3 | addons/cm_finance/models/expense.py, site-app/src/engineer/Expense.tsx | cm_finance/tests/test_finance.py::test_site_expense_posts_once_and_balances, ::test_phone_expense_is_idempotent_private_and_respects_closed_periods | complete |
| M10-06 | B | P1–P3 | addons/cm_finance/models/report.py | cm_finance/tests/test_reports.py::test_earned_value_cost_and_profit_reconcile_to_source | complete |
| M10-07 | B | P1–P3 | addons/cm_finance/models/loan.py, addons/cm_finance/models/report.py (_report_cash) | cm_finance/tests/test_finance.py::test_loan_plan_clears_exactly_and_posts_interest, cm_finance/tests/test_reports.py::test_cash_forecast_lists_every_expected_payment_once | complete |
| M10-08 | B | P1–P3 | addons/cm_ledger/models/closed_period.py, addons/cm_ledger/models/res_company.py | cm_ledger/tests/test_cost_ledger.py::test_closed_period_blocks_costs_and_site_records | complete |
| M10-09 | B | P1–P3 | addons/cm_labour/models/payroll.py, addons/cm_finance/models/report.py | cm_finance/tests/test_reports.py::test_statements_balance; ::test_cash_flow_and_equity_agree_with_the_other_statements; ::test_registered_payments_reach_cash_and_never_change_the_forecast | complete |
| M11-01 | A | P4 | cm_quality/models/test_record.py | cm_quality/tests/test_quality.py::test_confirm_without_lab_bill_does_not_post | complete |
| M11-02 | A | P4 | cm_quality/models/checklist.py, incident.py | cm_quality/tests/test_quality.py::test_checklist_any_fail_computed_from_lines, ::test_incident_close_requires_corrective_action | complete |
| M11-03 | A | P4 | cm_audit_finding.py:24 | — | partial |
| M11-04 | A | P4 | cm_quality/models/test_record.py:50-66 | cm_quality/tests/test_quality.py::test_confirm_with_lab_bill_posts_to_ledger, ::test_confirm_without_cost_code_flags_missing | complete |
| M11-05 | A | P4 | cm_quality/models/permit.py | cm_quality/tests/test_quality.py::test_permit_expiry_alert_within_30_days | complete |
| M12-01 | A | P4 | cm_documents/models/document.py | cm_documents/tests/test_documents.py::test_new_version_supersedes_without_changing_the_old_one, ::test_old_version_cannot_be_edited, ::test_cannot_delete_a_version, ::test_cannot_supersede_an_already_superseded_version | complete |
| M12-02 | A | P4 | cm_site_app/models/cm_sync_operation.py:_cm_attach, cm_store/models/sync.py | cm_store/tests/test_store.py::test_challan_photo_attaches_to_receipt_by_uuid_and_hash; cm_site_app/tests/test_ops.py::test_attachment_only_for_registered_models | partial |
| M12-03 | A | P4 | site-app/src/store.ts:107 | site-app/src/sync.test.ts; test_sync.py photo idempotency | complete |
| M12-04 | A | P4 | cm_documents/security/cm_documents_security.xml, cm_dpr/models/ir_attachment.py:10 | cm_documents/tests/test_documents.py::test_hidden_project_is_not_visible | complete |
| M13-01 | B | P3 | addons/cm_finance/models/alerts.py, addons/cm_finance/models/report.py (_report_daily) | cm_finance/tests/test_reports.py::test_alerts_open_the_right_records | complete |
| M13-02 | B | P3 | addons/cm_finance/models/report.py | cm_finance/tests/test_reports.py::test_earned_value_cost_and_profit_reconcile_to_source | complete |
| M13-03 | B | P3 | addons/cm_finance/models/report.py (_value, _report_items) | cm_finance/tests/test_reports.py::test_unknown_figures_are_not_zero | complete |
| M13-04 | B | P3 | addons/cm_finance/models/alerts.py, addons/cm_tender/models/alerts.py, addons/cm_plant_finance/models/plant.py | cm_finance/tests/test_reports.py::test_alerts_open_the_right_records, cm_plant_finance/tests/test_plant_gate.py::test_rental_and_permit_dates_reach_the_attention_list | complete |
| M13-05 | B | P3 | addons/cm_finance/models/report.py, addons/cm_finance/static/src/reports.js | cm_finance/tests/test_reports.py::test_earned_value_cost_and_profit_reconcile_to_source | complete |
| M13-06 | B | P3 | — | — | missing |
| X-01 | shared | all | addons/cm_ledger/models/cost_line.py | cm_ledger/tests/test_cost_ledger.py::test_invalid_events_are_rejected | complete |
| X-02 | shared | all | cm_security.xml, test_cm_base.py | cm_base/tests/test_cm_base.py | complete |
| X-03 | shared | all | cm_site_log.py:70-80 | cm_dpr/tests/test_site_log.py | complete |
| X-04 | shared | all | cm_audit/models/cm_audit_log.py:11, test_audit.py | cm_audit/tests/test_audit.py | complete |
| X-05 | B | all | addons/cm_ledger/models/closed_period.py | cm_ledger/tests/test_cost_ledger.py::test_closed_period_blocks_costs_and_site_records | complete |
| X-06 | shared | all | docs/OPERATIONS.md, docker-compose.prod.yml, addons/cm_ledger/security/cm_ledger_security.xml | cm_ledger/tests/test_cost_ledger.py::test_office_roles_can_export_and_site_roles_cannot; docs/prd-v2/INTEGRATION_REPORT.md (restore test) | complete |
| X-07 | shared | all | site-app/src/i18n.ts | site-app/src/i18n.test.ts; scripts/e2e-phone.mjs (home-nepali, store-home-nepali) | partial |
| X-08 | shared | all | cm_base/bikram_sambat.py:31-70, test_bikram_sambat.py, site-app/src/bs.test.ts | cm_base/tests/test_bikram_sambat.py; site-app/src/bs.test.ts | complete |
| X-09 | shared | all | addons/cm_base/bikram_sambat.py (fiscal_year) | cm_ledger/tests/test_cost_ledger.py::test_nepali_fiscal_year | complete |
| X-10 | B | all | site-app/src/manager/Approvals.tsx, addons/cm_procurement/models/approval.py | cm_planning/tests/test_report_and_sync.py::test_mixed_request_through_the_outbox, site-app/src/requests.test.ts, scripts/e2e-phone.mjs | complete |
| X-11 | A/B | all | site-app/src/App.tsx, site-app/src/StoreApp.tsx, site-app/src/engineer/Home.tsx | scripts/e2e-phone.mjs, site-app/src/stores.test.ts | complete |
| X-12 | shared | all | site-app/src/engineer/Request.tsx, site-app/src/engineer/Report.tsx | scripts/e2e-phone.mjs | complete |
| X-13 | shared | all | — | — | missing |
| X-14 | shared | all | site-app/src/ui.tsx (Tip), site-app/src/engineer/More.tsx | — | complete |
| X-15 | shared | all | cm_site_log_lines.py HOURS | cm_dpr/tests/test_site_log.py::test_hours_and_fuel_are_decimal_not_float | complete |
| X-16 | shared | all | addons/cm_site_app/tests/fixtures/ops_push_v1.json | test_ops.py::test_contract_fixture_round_trip; outbox.test.ts::round-trips the shared contract fixture | complete |
| X-17 | owner | all | CLAUDE.md | — (doc) | complete |
| SYNC-01 | A | P0 | App.tsx:78 | test_sync.py::test_masters_respect_visibility_and_roles | complete |
| SYNC-02 | A | P0 | — | — | missing |
| SYNC-03 | A | P0 | site-app/src/outbox.ts: enqueue, outbox.test.ts | outbox.test.ts::is durable before success… | complete (P0) |
| SYNC-04 | A | P0 | cm_site_app/models/cm_sync_operation.py, test_ops.py | test_ops.py::test_applied_once_then_duplicate_returns_original_result; outbox.test.ts::keeps everything when offline… | complete (P0) |
| SYNC-05 | A | P0 | — | — | missing |
| SYNC-06 | A | P0 | site-app/src/stores.ts:putFormDraft, outbox.ts | stores.test.ts::keeps a saved draft…; outbox.test.ts | complete |
| SYNC-07 | A | P0 | — | — | missing |
| SYNC-08 | A | P0 | site-app/src/StoreApp.tsx:sync, stores.ts:backoff | stores.test.ts::backs off…; evidence/p1-stores-offline-and-concurrency.txt (auto-sync after reconnect) | complete |
| SYNC-09 | A | P0 | — | test_ops.py::test_rejected_op_is_isolated_and_not_remembered | complete (P0) |
| SYNC-10 | A | P0 | — | test_ops.py::test_hidden_project_is_access_denied, ::test_op_id_of_another_user_is_not_replayed | partial |
| SYNC-11 | A | P0 | cm_store/models/stock.py:_cm_take, cm_site_app/models/cm_sync_operation.py | cm_store/tests/test_store.py::test_two_devices_cannot_drive_server_stock_negative; live 2-session HTTP test in evidence/p1-stores-offline-and-concurrency.txt | complete |
| SYNC-12 | A | P0 | outbox.test.ts | test_ops.py::test_locked_log_is_conflict_and_can_be_resubmitted; outbox.test.ts::round-trips… | complete (P0) |
| SYNC-13 | A | P0 | cm_site_log.py:_cm_sync_push | — | partial |
| SYNC-14 | A | P0 | sync.ts, outbox.ts:flushOutbox, stores.ts:queuePhoto | site-app/src/sync.test.ts; stores.test.ts::sends a queued challan photo…; cm_store/tests/test_store.py::test_challan_photo_attaches_to_receipt_by_uuid_and_hash | complete |
| SYNC-15 | A | P0 | site-app/src/StoreApp.tsx:SyncPill | — (screenshots evidence/store-*.png; e2e log) | complete |
| SYNC-16 | A | P0 | main.tsx | — (one-line browser API; manual) | complete (P0) |
| SYNC-17 | A | P0 | store.ts:56, outbox.ts: opsFor | outbox.test.ts::is durable before success… (per-user) | complete |
| SYNC-18 | A | P0 | api.ts | — | partial |
| DES-01 | A | P0 | site-app/src/styles.css :root | — (visual regression pending P1) | complete (P0) |
| DES-02 | A | P0 | design-system/site-to-bill/MASTER.md, site-app/src/styles.css | — (doc/visual) | complete |
| DES-03 | A | P1 | site-app/src/StoreApp.tsx:Home, styles.css | — visual: docs/prd-v2/evidence/store-home-360.png, -320.png | complete |
| DES-04 | A | P1 | site-app/src/StoreApp.tsx:Receive | — visual: evidence/store-receive-360.png, -320.png | complete |
| DES-05 | A | P1 | site-app/src/StoreApp.tsx:Issue | — visual: evidence/store-issue-360.png, -320.png | complete |
| DES-06 | B | P2 | site-app/src/engineer/Home.tsx | scripts/e2e-phone.mjs, docs/prd-v2/screens/b-m4-engineer-home.png | complete |
| DES-07 | B | P2 | site-app/src/engineer/Report.tsx | scripts/e2e-phone.mjs, docs/prd-v2/screens/b-m5-daily-report.png | complete |
| DES-08 | B | P1 | site-app/src/engineer/Request.tsx | scripts/e2e-phone.mjs, docs/prd-v2/screens/b-m6-request-material.png | complete |
| DES-09 | A | P1 | site-app/src/StoreApp.tsx | — | partial |
| DES-10 | A/B | P1–P4 | scripts/e2e-phone.mjs, scripts/e2e-phone.sh, docs/prd-v2/screens/b-*.png | CI job phone-e2e: six mockup screens, 320 and 390 px, Nepali labels | complete |
