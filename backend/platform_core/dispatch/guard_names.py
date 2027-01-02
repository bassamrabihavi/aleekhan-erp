"""Rule name of a guard of 0904 / 0907, or of a CHECK of the stock and delivery tables, -> reason.

Named are the rules that a person can meet: another command was faster, or a fact changed that the engine
read before its lock. A rule that only a wrong statement of the engine can break is not here; it goes through
``engine.dbrules`` like in the other modules, and ``test_phase09_stock_engine_pure`` lists every such name."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from .refusals import R9

STOCK: Final[Mapping[str, R9]] = {
    "ck_fg_location_empty_to_retire": R9.LOCATION_NOT_EMPTY,
    # receipt
    "ck_fg_receipt_erp_once": R9.STATE_NOT_ALLOWED,
    "ck_fg_receipt_release_active": R9.QC_RELEASE_NOT_ACTIVE,
    "ck_fg_receipt_not_from_return": R9.STATE_NOT_ALLOWED,
    "ck_fg_receipt_unit": R9.INVALID,
    "ck_fg_receipt_location": R9.STATE_NOT_ALLOWED,
    "ck_fg_receipt_within_receivable": R9.RECEIPT_EXCEEDS_RELEASE,
    "ck_fg_receipt_within_release": R9.RECEIPT_EXCEEDS_RELEASE,
    "ck_fg_receipt_discrepancy_resolver_not_counter": R9.APPROVER_IS_MAKER,
    "ck_fg_receipt_discrepancy_resolved_by_other": R9.APPROVER_IS_MAKER,
    "ck_fg_receipt_discrepancy_goods_found": R9.GOODS_NOT_RECEIVED,
    # ledger and balance
    "ck_fg_stock_ledger_release_in_force": R9.QC_RELEASE_NOT_ACTIVE,
    "ck_fg_stock_ledger_to_location_active": R9.STATE_NOT_ALLOWED,
    "ck_fg_stock_ledger_quarantine_kept": R9.QC_HOLD_ACTIVE,
    "ck_fg_stock_ledger_within_release": R9.RECEIPT_EXCEEDS_RELEASE,
    "ck_fg_stock_ledger_surplus_restores": R9.COUNT_SURPLUS_NOT_RECEIVED,
    "ck_fg_stock_ledger_issue_open": R9.STATE_NOT_ALLOWED,
    "ck_fg_stock_ledger_issue_quantity": R9.DISPOSITION_QTY_EXCEEDED,
    "ck_fg_stock_balance_on_hand_nonneg": R9.STOCK_NOT_AVAILABLE,
    "ck_fg_stock_balance_picked_within_on_hand": R9.STOCK_NOT_AVAILABLE,
    # count
    "ck_fg_count_location": R9.STATE_NOT_ALLOWED,
    "ck_fg_count_has_lines": R9.COUNT_EMPTY,
    "ck_fg_count_cancel_without_lines": R9.STATE_NOT_ALLOWED,
    "ck_fg_count_cancelled_by_starter": R9.STATE_NOT_ALLOWED,
    "ck_fg_count_stale": R9.COUNT_STALE,
    "ck_fg_count_decided_by_outsider": R9.APPROVER_IS_MAKER,
    "ck_fg_count_decided_by_other": R9.APPROVER_IS_MAKER,
    "ck_fg_count_difference_needs_reason": R9.REQUIRED,
    "ck_fg_count_line_open_only": R9.STATE_NOT_ALLOWED,
    "ck_fg_count_line_counter_only": R9.STATE_NOT_ALLOWED,
}

# Pick, departure, delivery and returns.
DELIVERY: Final[Mapping[str, R9]] = {
    "ck_dispatch_shipment_order_released": R9.ORDER_ON_HOLD,
    "ck_dispatch_shipment_serial_shippable": R9.SERIAL_NOT_SHIPPABLE,
    "ck_dispatch_shipment_pick_whole": R9.PICK_INCOMPLETE,
    "ck_dispatch_shipment_line_within_outstanding": R9.SHIP_EXCEEDS_ORDER,
    "ck_dispatch_shipment_departure_time": R9.INVALID,
    "ck_dispatch_shipment_late_entry_reasoned": R9.REQUIRED,
    "ck_dispatch_shipment_accounted": R9.RECEIPT_QTY_MISMATCH,
    "ck_dispatch_shipment_no_open_return": R9.SHIPMENT_HAS_OPEN_RETURN,
    "ck_dispatch_shipment_permit_booked": R9.GRADE_NOT_ELIGIBLE,
    "ck_dispatch_shipment_line_results_within_qty": R9.RECEIPT_QTY_MISMATCH,
    "ck_dispatch_shipment_line_results_grow": R9.RECEIPT_QTY_MISMATCH,
    "ck_dispatch_shipment_line_used_by_return": R9.RETURN_EXCEEDS_DELIVERED,
    "ck_dispatch_shipment_line_replaced": R9.SHIP_EXCEEDS_ORDER,
    "ck_dispatch_shipment_line_waits_for_count": R9.SHIPMENT_HAS_OPEN_RETURN,
    "ck_dispatch_pick_release_active": R9.QC_RELEASE_NOT_ACTIVE,  # the engine tells a hold apart before
    "ck_dispatch_pick_serial": R9.INVALID,
    "ck_dispatch_pick_location": R9.LOCATION_IN_QUARANTINE,
    "ck_dispatch_pick_grade": R9.GRADE_NOT_ELIGIBLE,
    "ck_dispatch_pick_receipt_stands": R9.STOCK_NOT_AVAILABLE,
    "ck_dispatch_pick_not_blocked": R9.STOCK_NOT_AVAILABLE,
    "ck_dispatch_pick_in_stock": R9.STOCK_NOT_AVAILABLE,
    "ck_dispatch_pick_matched_only": R9.STATE_NOT_ALLOWED,
    "ck_dispatch_delivery_proof_after_departure": R9.STATE_NOT_ALLOWED,
    "ck_dispatch_delivery_proof_corrects": R9.STATE_NOT_ALLOWED,
    "ck_dispatch_delivery_proof_day": R9.INVALID,
    "ck_dispatch_delivery_proof_file": R9.INVALID,
    "uq_dispatch_return_receipt_once": R9.RECEIPT_ALREADY_RETURNED,
    "ck_dispatch_return_reversed_alone": R9.RECEIPT_ALREADY_RETURNED,
    "ck_dispatch_return_cancel_origin": R9.STATE_NOT_ALLOWED,
    "ck_dispatch_return_refusal_corrected": R9.STATE_NOT_ALLOWED,
    "ck_dispatch_return_counted_by_other": R9.APPROVER_IS_MAKER,
    "ck_dispatch_return_by_other": R9.APPROVER_IS_MAKER,
    "ck_dispatch_return_counted_within_qty": R9.RETURN_EXCEEDS_DELIVERED,
    "ck_dispatch_return_reinspected": R9.RETURN_NOT_REINSPECTED,
    "ck_dispatch_return_decided": R9.RETURN_NOT_REINSPECTED,
    "ck_dispatch_return_outcome_reinspected": R9.RETURN_NOT_REINSPECTED,
    "ck_dispatch_return_within_release": R9.RETURN_EXCEEDS_DELIVERED,
    "ck_dispatch_return_within_line": R9.RETURN_EXCEEDS_DELIVERED,
    "ck_dispatch_return_of_departed_line": R9.STATE_NOT_ALLOWED,
    "ck_dispatch_return_as_decided": R9.DISPOSITION_QTY_EXCEEDED,
    "ck_dispatch_return_release_held": R9.STATE_NOT_ALLOWED,
    "ck_dispatch_return_whole_stock": R9.STOCK_NOT_AVAILABLE,
    "ck_dispatch_return_goods_waiting": R9.STOCK_NOT_AVAILABLE,
    "ck_dispatch_return_goods_in_stock": R9.STOCK_NOT_AVAILABLE,
    "ck_fg_stock_ledger_within_return": R9.RETURN_EXCEEDS_DELIVERED,
    "ck_fg_stock_ledger_released_again": R9.QC_RELEASE_NOT_ACTIVE,
}

STOCK_AND_DELIVERY: Final[Mapping[str, R9]] = {**STOCK, **DELIVERY}
