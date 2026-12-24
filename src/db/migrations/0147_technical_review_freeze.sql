-- D798: acceptance freezes reconciled technical evidence without a second review.
-- The acceptance role already updates the review status; grant only this snapshot column.
grant update (technical_snapshot) on inspections to dodo_audit_admin;
