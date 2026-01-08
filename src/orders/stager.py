"""Order stager - manages the queue of orders awaiting confirmation."""

from datetime import datetime, timedelta
from typing import Callable, Optional
from uuid import uuid4

from src.orders.models import OrderStatus, StagedOrder
from src.orders.validator import OrderValidator, ValidationResult, create_validator


class OrderStager:
    """Manages staged orders awaiting trader confirmation.

    Handles:
    - Queuing orders for confirmation
    - Order lifecycle (staged → confirmed → executed)
    - Automatic expiry of stale orders
    - Validation before staging
    """

    def __init__(
        self,
        validator: Optional[OrderValidator] = None,
        order_timeout_seconds: int = 300,
        on_order_staged: Optional[Callable[[StagedOrder], None]] = None,
        on_order_confirmed: Optional[Callable[[StagedOrder], None]] = None,
        on_order_executed: Optional[Callable[[StagedOrder], None]] = None,
    ):
        """Initialize the order stager.

        Args:
            validator: Order validator instance
            order_timeout_seconds: How long orders can stay staged
            on_order_staged: Callback when order is staged
            on_order_confirmed: Callback when order is confirmed
            on_order_executed: Callback when order is executed
        """
        self.validator = validator or create_validator()
        self.timeout = order_timeout_seconds

        # Callbacks
        self._on_staged = on_order_staged
        self._on_confirmed = on_order_confirmed
        self._on_executed = on_order_executed

        # Order storage
        self._orders: dict[str, StagedOrder] = {}
        self._by_conversation: dict[str, list[str]] = {}

    def stage_order(
        self,
        order: StagedOrder,
        skip_validation: bool = False,
    ) -> tuple[bool, Optional[ValidationResult]]:
        """Stage an order for confirmation.

        Args:
            order: Order to stage
            skip_validation: Skip validation (use with caution)

        Returns:
            Tuple of (success, validation_result)
        """
        # Validate unless skipped
        validation = None
        if not skip_validation:
            validation = self.validator.validate(order)
            if not validation.is_valid:
                return False, validation

        # Store the order
        self._orders[order.order_id] = order

        # Index by conversation
        if order.conversation_id not in self._by_conversation:
            self._by_conversation[order.conversation_id] = []
        self._by_conversation[order.conversation_id].append(order.order_id)

        # Trigger callback
        if self._on_staged:
            self._on_staged(order)

        return True, validation

    def get_order(self, order_id: str) -> Optional[StagedOrder]:
        """Get an order by ID."""
        return self._orders.get(order_id)

    def get_orders_for_conversation(
        self,
        conversation_id: str,
    ) -> list[StagedOrder]:
        """Get all orders for a conversation."""
        order_ids = self._by_conversation.get(conversation_id, [])
        return [
            self._orders[oid]
            for oid in order_ids
            if oid in self._orders
        ]

    def get_staged_orders(self) -> list[StagedOrder]:
        """Get all orders in STAGED status."""
        return [
            order for order in self._orders.values()
            if order.status == OrderStatus.STAGED
        ]

    def get_pending_orders(self) -> list[StagedOrder]:
        """Get all orders pending confirmation or execution."""
        pending_statuses = {
            OrderStatus.STAGED,
            OrderStatus.CONFIRMED,
            OrderStatus.EXECUTING,
        }
        return [
            order for order in self._orders.values()
            if order.status in pending_statuses
        ]

    def confirm_order(self, order_id: str) -> bool:
        """Confirm an order for execution.

        Args:
            order_id: ID of order to confirm

        Returns:
            True if confirmed, False if not found or invalid state
        """
        order = self._orders.get(order_id)
        if not order:
            return False

        if order.status != OrderStatus.STAGED:
            return False

        order.confirm()

        if self._on_confirmed:
            self._on_confirmed(order)

        return True

    def reject_order(self, order_id: str) -> bool:
        """Reject an order.

        Args:
            order_id: ID of order to reject

        Returns:
            True if rejected, False if not found
        """
        order = self._orders.get(order_id)
        if not order:
            return False

        order.reject()
        return True

    def mark_executed(
        self,
        order_id: str,
        price: float,
        venue: str = "MOCK",
    ) -> bool:
        """Mark an order as executed.

        Args:
            order_id: ID of order
            price: Execution price
            venue: Execution venue

        Returns:
            True if marked, False if not found
        """
        order = self._orders.get(order_id)
        if not order:
            return False

        order.execute(price, venue)

        if self._on_executed:
            self._on_executed(order)

        return True

    def mark_failed(self, order_id: str, reason: str = "") -> bool:
        """Mark an order as failed.

        Args:
            order_id: ID of order
            reason: Failure reason

        Returns:
            True if marked, False if not found
        """
        order = self._orders.get(order_id)
        if not order:
            return False

        order.status = OrderStatus.FAILED
        order.updated_at = datetime.now()
        return True

    def cancel_order(self, order_id: str) -> bool:
        """Cancel an order.

        Args:
            order_id: ID of order to cancel

        Returns:
            True if cancelled, False if not found or already executed
        """
        order = self._orders.get(order_id)
        if not order:
            return False

        # Can't cancel executed orders
        if order.status in (OrderStatus.EXECUTED, OrderStatus.PARTIALLY_FILLED):
            return False

        order.status = OrderStatus.CANCELLED
        order.updated_at = datetime.now()
        return True

    def expire_stale_orders(self) -> int:
        """Expire orders that have been staged too long.

        Returns:
            Number of orders expired
        """
        cutoff = datetime.now() - timedelta(seconds=self.timeout)
        expired = 0

        for order in self._orders.values():
            if order.status == OrderStatus.STAGED and order.created_at < cutoff:
                order.status = OrderStatus.CANCELLED
                order.updated_at = datetime.now()
                expired += 1

        return expired

    def cleanup_old_orders(self, max_age_hours: int = 24) -> int:
        """Remove old completed orders from memory.

        Args:
            max_age_hours: Remove orders older than this

        Returns:
            Number of orders removed
        """
        cutoff = datetime.now() - timedelta(hours=max_age_hours)
        completed_statuses = {
            OrderStatus.EXECUTED,
            OrderStatus.CANCELLED,
            OrderStatus.REJECTED,
            OrderStatus.FAILED,
        }

        to_remove = [
            oid for oid, order in self._orders.items()
            if order.status in completed_statuses and order.updated_at < cutoff
        ]

        for oid in to_remove:
            order = self._orders.pop(oid)
            # Clean up conversation index
            if order.conversation_id in self._by_conversation:
                conv_orders = self._by_conversation[order.conversation_id]
                if oid in conv_orders:
                    conv_orders.remove(oid)

        return len(to_remove)

    def get_stats(self) -> dict:
        """Get statistics about staged orders."""
        stats = {
            "total": len(self._orders),
            "staged": 0,
            "confirmed": 0,
            "executing": 0,
            "executed": 0,
            "cancelled": 0,
            "rejected": 0,
            "failed": 0,
        }

        for order in self._orders.values():
            status_key = order.status.value
            if status_key in stats:
                stats[status_key] += 1

        return stats


def create_order_stager(
    order_timeout_seconds: int = 300,
) -> OrderStager:
    """Factory function to create an OrderStager."""
    return OrderStager(order_timeout_seconds=order_timeout_seconds)
