"""FastAPI trader dashboard for order confirmation."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import json
from uuid import uuid4

from src.nlp.pipeline import NLPPipeline, create_pipeline
from src.orders.stager import OrderStager, create_order_stager
from src.orders.models import OrderStatus


# =============================================================================
# Request/Response Models
# =============================================================================

class MessageRequest(BaseModel):
    """Request to process a trading message."""
    text: str
    conversation_id: str
    sender: str = "client"
    sender_firm: Optional[str] = None


class ParseResponse(BaseModel):
    """Response from parsing a message."""
    raw_message: str
    intent: str
    intent_confidence: float
    entities: dict
    recommended_action: str
    authority_level: int
    staged_order_id: Optional[str] = None
    clarification_needed: Optional[str] = None
    parse_time_ms: float
    quote_age_seconds: Optional[float] = None
    quote_version: Optional[int] = None
    quote_id: Optional[str] = None
    quote_bid: Optional[float] = None
    quote_ask: Optional[float] = None


class OrderResponse(BaseModel):
    """Response with order details."""
    order_id: str
    conversation_id: str
    client_name: str
    client_firm: Optional[str]
    currency_pair: str
    side: str
    amount: float
    price: Optional[float]
    confidence_score: float
    authority_level: int
    status: str
    created_at: str
    raw_message: str


class ConfirmRequest(BaseModel):
    """Request to confirm an order."""
    order_id: str


class StatsResponse(BaseModel):
    """System statistics."""
    total_orders: int
    staged: int
    confirmed: int
    executed: int
    cancelled: int
    active_conversations: int


# =============================================================================
# Application State
# =============================================================================

class ConnectionManager:
    """Manage WebSocket connections."""

    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        print(f"✅ WebSocket connected. Total connections: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
        print(f"❌ WebSocket disconnected. Total connections: {len(self.active_connections)}")

    async def broadcast(self, message: dict):
        """Broadcast message to all connected clients."""
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                print(f"Error broadcasting to connection: {e}")
                disconnected.append(connection)

        # Clean up disconnected clients
        for conn in disconnected:
            if conn in self.active_connections:
                self.active_connections.remove(conn)


class AppState:
    """Application state container."""

    def __init__(self):
        self.pipeline: Optional[NLPPipeline] = None
        self.stager: Optional[OrderStager] = None
        self.manager: ConnectionManager = ConnectionManager()


app_state = AppState()


# =============================================================================
# Lifespan Management
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan."""
    # Startup
    app_state.pipeline = create_pipeline()
    app_state.stager = create_order_stager()
    yield
    # Shutdown
    app_state.pipeline = None
    app_state.stager = None


# =============================================================================
# FastAPI Application
# =============================================================================

app = FastAPI(
    title="TraderLLM",
    description="NLP-powered FX trading order staging system",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
STATIC_DIR = Path(__file__).parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# =============================================================================
# WebSocket Endpoint
# =============================================================================

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time updates."""
    await app_state.manager.connect(websocket)
    try:
        while True:
            # Keep connection alive and listen for client messages
            data = await websocket.receive_text()
            # Echo back for debugging
            await websocket.send_json({"type": "echo", "message": data})
    except WebSocketDisconnect:
        app_state.manager.disconnect(websocket)


# =============================================================================
# API Endpoints
# =============================================================================

@app.get("/")
async def root():
    """Serve the main dashboard UI."""
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"status": "ok", "service": "TraderLLM", "version": "0.1.0"}


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok", "service": "TraderLLM", "version": "0.1.0"}


@app.get("/favicon.ico")
async def favicon():
    """Return empty response for favicon to suppress 404."""
    from fastapi.responses import Response
    return Response(content=b"", media_type="image/x-icon")


@app.post("/api/parse", response_model=ParseResponse)
async def parse_message(request: MessageRequest):
    """Parse a trading message.

    Extracts intent, entities, and determines if order should be staged.
    """
    if not app_state.pipeline:
        raise HTTPException(status_code=503, detail="Pipeline not initialized")

    # Process the message
    result = app_state.pipeline.process_text(
        text=request.text,
        conversation_id=request.conversation_id,
        sender=request.sender,
        sender_firm=request.sender_firm,
    )

    # If RFQ intent detected, auto-fetch quote from OTC API
    quote_data = None
    if result.intent.intent.value == "rfq" and result.entities.currency_pair:
        pair = result.entities.currency_pair.value.replace("/", "")
        notional = result.entities.amount or 1_000_000
        
        quote_req = CreateQuoteRequest(
            pair=pair,
            notional=notional,
            client_account=request.sender,
            ttl_seconds=15,
        )
        quote_data = await create_quote(quote_req)
        
        # Store quote in conversation state
        if app_state.pipeline:
            app_state.pipeline.set_quote(
                request.conversation_id,
                quote_data.bid,
                quote_data.ask,
            )
        
        # Broadcast quote to UI
        await app_state.manager.broadcast({
            "type": "quote_received",
            "quote": {
                "pair": quote_data.pair,
                "bid": quote_data.bid,
                "ask": quote_data.ask,
                "spread_pips": quote_data.spread_pips,
                "quote_id": quote_data.quote_id,
                "ttl_seconds": quote_data.ttl_seconds,
            },
        })

    # Broadcast parsing result via WebSocket
    await app_state.manager.broadcast({
        "type": "parsing_result",
        "result": {
            "original_text": result.raw_message,
            "intent": {
                "intent": result.intent.intent.value,
                "confidence": result.intent.confidence,
            },
            "entities": {
                "currency_pair": result.entities.currency_pair.value if result.entities.currency_pair else None,
                "amount": result.entities.amount,
                "side": result.entities.side.value if result.entities.side else None,
                "price": result.entities.price,
                "bid_price": result.entities.bid_price,
                "ask_price": result.entities.ask_price,
            },
        },
    })

    # Get conversation state and broadcast
    state = app_state.pipeline.get_conversation_state(request.conversation_id)
    if state:
        await app_state.manager.broadcast({
            "type": "conversation_update",
            "state": {
                "phase": state.phase.value,
                "accumulated_entities": {
                    "currency_pair": state.currency_pair.value if state.currency_pair else None,
                    "amount": state.amount,
                    "side": state.side.value if state.side else None,
                    "price": state.bid_price or state.ask_price,
                },
                "last_intent": result.intent.intent.value,
                "quote_age_seconds": state.get_quote_age_seconds(),
                "quote_version": state.quote_version,
                "quote_id": state.quote_id,
            },
        })

    # If order should be staged, stage it
    staged_order_id = None
    if result.recommended_action == "stage" and result.staged_order:
        from src.orders.models import StagedOrder

        staged = StagedOrder(
            conversation_id=request.conversation_id,
            client_name=request.sender,
            client_firm=request.sender_firm,
            order=result.staged_order,
            confidence_score=result.overall_confidence,
            authority_level=result.authority_level,
            raw_message=result.raw_message,
        )

        success, _ = app_state.stager.stage_order(staged)
        if success:
            staged_order_id = staged.order_id

            # Broadcast order staged event
            await app_state.manager.broadcast({
                "type": "order_staged",
                "order": {
                    "order_id": staged.order_id,
                    "pair": staged.order.currency_pair.value,
                    "side": staged.order.side.value,
                    "amount": staged.order.amount,
                    "price": staged.order.price,
                    "confidence": staged.confidence_score,
                },
            })

    return ParseResponse(
        raw_message=result.raw_message,
        intent=result.intent.intent.value,
        intent_confidence=result.intent.confidence,
        entities={
            "currency_pair": result.entities.currency_pair.value if result.entities.currency_pair else None,
            "amount": result.entities.amount,
            "side": result.entities.side.value if result.entities.side else None,
            "price": result.entities.price,
            "bid_price": result.entities.bid_price,
            "ask_price": result.entities.ask_price,
        },
        recommended_action=result.recommended_action,
        authority_level=result.authority_level,
        staged_order_id=staged_order_id,
        clarification_needed=result.clarification_needed,
        parse_time_ms=result.parse_time_ms,
        quote_age_seconds=state.get_quote_age_seconds() if state else None,
        quote_version=state.quote_version if state else None,
        quote_id=state.quote_id if state else None,
        quote_bid=quote_data.bid if quote_data else None,
        quote_ask=quote_data.ask if quote_data else None,
    )


# =============================================================================
# Mock OTC Provider API (focus: quote age/freshness)
# =============================================================================

class CreateQuoteRequest(BaseModel):
    pair: str
    notional: float
    client_account: str
    ttl_seconds: int = 15


class QuotePayload(BaseModel):
    quote_id: str
    pair: str
    notional: float
    bid: float
    ask: float
    spread_pips: float
    quote_version: int
    quoted_at: str
    expires_at: str
    ttl_seconds: int
    age_seconds: float
    fresh: bool
    provider: str = "mock-otc-v1"


class ExecuteOrderRequest(BaseModel):
    quote_id: str
    quote_version: int
    pair: str
    side: str  # "buy" | "sell"
    notional: float
    client_account: str
    time_in_force: str = "IOC"


class ExecuteOrderResponse(BaseModel):
    order_id: str
    status: str
    avg_price: float
    filled_notional: float
    executed_at: str
    quote_id: str
    quote_version: int
    quote_age_seconds: float


OTC_QUOTES: dict[str, dict] = {}
OTC_ORDERS: dict[str, dict] = {}


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _compute_quote_view(q: dict) -> QuotePayload:
    now = _now_utc()
    quoted_at = q["quoted_at"]
    expires_at = q["expires_at"]
    age = (now - quoted_at).total_seconds()
    fresh = now <= expires_at
    spread_pips = round((q["ask"] - q["bid"]) * 10000, 2)
    return QuotePayload(
        quote_id=q["quote_id"],
        pair=q["pair"],
        notional=q["notional"],
        bid=q["bid"],
        ask=q["ask"],
        spread_pips=spread_pips,
        quote_version=q["quote_version"],
        quoted_at=quoted_at.isoformat(),
        expires_at=expires_at.isoformat(),
        ttl_seconds=q["ttl_seconds"],
        age_seconds=age,
        fresh=fresh,
    )


@app.post("/v1/otc/quotes", response_model=QuotePayload)
async def create_quote(req: CreateQuoteRequest):
    """Create a two-way quote with TTL and expose age/freshness."""
    quote_id = f"q_{uuid4().hex[:12]}"
    # Deterministic mock prices per pair (fixed spread)
    base_mid = {
        "EURUSD": 1.2585,
        "GBPUSD": 1.2585,
        "USDJPY": 158.85,
        "AUDUSD": 0.7050,
    }.get(req.pair.upper(), 1.2585)
    spread = 0.0004 if "JPY" not in req.pair.upper() else 0.04
    bid = round(base_mid - spread / 2, 5 if "JPY" not in req.pair.upper() else 2)
    ask = round(base_mid + spread / 2, 5 if "JPY" not in req.pair.upper() else 2)

    quoted_at = _now_utc()
    expires_at = quoted_at + timedelta(seconds=req.ttl_seconds)
    payload = {
        "quote_id": quote_id,
        "pair": req.pair.upper(),
        "notional": req.notional,
        "bid": bid,
        "ask": ask,
        "quote_version": 1,
        "quoted_at": quoted_at,
        "expires_at": expires_at,
        "ttl_seconds": req.ttl_seconds,
    }
    OTC_QUOTES[quote_id] = payload
    return _compute_quote_view(payload)


@app.get("/v1/otc/quotes/{quote_id}", response_model=QuotePayload)
async def get_quote(quote_id: str):
    q = OTC_QUOTES.get(quote_id)
    if not q:
        raise HTTPException(status_code=404, detail="Quote not found")
    return _compute_quote_view(q)


@app.post("/v1/otc/orders", response_model=ExecuteOrderResponse)
async def execute_order(req: ExecuteOrderRequest):
    q = OTC_QUOTES.get(req.quote_id)
    if not q:
        raise HTTPException(status_code=404, detail="Quote not found")

    # Version and freshness checks
    now = _now_utc()
    age = (now - q["quoted_at"]).total_seconds()
    if req.quote_version != q["quote_version"] or now > q["expires_at"]:
        raise HTTPException(
            status_code=412,
            detail={
                "code": "QUOTE_STALE",
                "message": "Quote expired or version mismatch",
                "details": {
                    "quote_id": q["quote_id"],
                    "expected_version": req.quote_version,
                    "current_version": q["quote_version"],
                    "age_seconds": age,
                    "expires_at": q["expires_at"].isoformat(),
                },
            },
        )

    order_id = f"o_{uuid4().hex[:12]}"
    price = q["ask"] if req.side.lower() == "buy" else q["bid"]
    exec_payload = {
        "order_id": order_id,
        "status": "filled",
        "avg_price": price,
        "filled_notional": req.notional,
        "executed_at": _now_utc().isoformat(),
        "quote_id": q["quote_id"],
        "quote_version": q["quote_version"],
        "quote_age_seconds": age,
    }
    OTC_ORDERS[order_id] = exec_payload
    return ExecuteOrderResponse(**exec_payload)


@app.get("/v1/otc/orders/{order_id}", response_model=ExecuteOrderResponse)
async def get_order(order_id: str):
    o = OTC_ORDERS.get(order_id)
    if not o:
        raise HTTPException(status_code=404, detail="Order not found")
    return ExecuteOrderResponse(**o)


# =============================================================================
# Safe server-side quote announcement (prevents price hallucinations)
# =============================================================================

class QuoteAnnounceRequest(BaseModel):
    conversation_id: str


class QuoteAnnounceResponse(BaseModel):
    conversation_id: str
    text: str
    quote_id: Optional[str]
    quote_version: Optional[int]
    quote_age_seconds: Optional[float]
    fresh: bool


@app.post("/v1/messages/quote_announce", response_model=QuoteAnnounceResponse)
async def quote_announce(req: QuoteAnnounceRequest):
    """Render a quote announcement strictly from server state (no LLM strings).

    Returns a safely formatted message using the stored quote data and freshness.
    """
    state = app_state.pipeline.get_conversation_state(req.conversation_id) if app_state.pipeline else None
    if not state or not state.bid_price or not state.ask_price:
        raise HTTPException(status_code=412, detail="No quote available to announce")

    age = state.get_quote_age_seconds()
    fresh = state.is_quote_valid()
    pair = state.currency_pair.value if state.currency_pair else "PAIR"

    # Format with appropriate decimals depending on pair type
    is_jpy = pair.endswith("JPY")
    fmt = "{:.2f}" if is_jpy else "{:.5f}"
    bid_str = fmt.format(state.bid_price)
    ask_str = fmt.format(state.ask_price)
    ttl = state.quote_valid_seconds

    if fresh:
        text = f"{pair} {bid_str}/{ask_str} (valid {ttl}s)"
    else:
        text = f"{pair} {bid_str}/{ask_str} (stale, refresh needed)"

    return QuoteAnnounceResponse(
        conversation_id=req.conversation_id,
        text=text,
        quote_id=state.quote_id,
        quote_version=state.quote_version,
        quote_age_seconds=age,
        fresh=fresh,
    )


@app.get("/orders", response_model=list[OrderResponse])
async def get_staged_orders():
    """Get all staged orders awaiting confirmation."""
    if not app_state.stager:
        raise HTTPException(status_code=503, detail="Stager not initialized")

    orders = app_state.stager.get_staged_orders()

    return [
        OrderResponse(
            order_id=order.order_id,
            conversation_id=order.conversation_id,
            client_name=order.client_name,
            client_firm=order.client_firm,
            currency_pair=order.order.currency_pair.value,
            side=order.order.side.value,
            amount=order.order.amount,
            price=order.order.price,
            confidence_score=order.confidence_score,
            authority_level=order.authority_level,
            status=order.status.value,
            created_at=order.created_at.isoformat(),
            raw_message=order.raw_message,
        )
        for order in orders
    ]


@app.get("/orders/{order_id}", response_model=OrderResponse)
async def get_order(order_id: str):
    """Get details of a specific order."""
    if not app_state.stager:
        raise HTTPException(status_code=503, detail="Stager not initialized")

    order = app_state.stager.get_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    return OrderResponse(
        order_id=order.order_id,
        conversation_id=order.conversation_id,
        client_name=order.client_name,
        client_firm=order.client_firm,
        currency_pair=order.order.currency_pair.value,
        side=order.order.side.value,
        amount=order.order.amount,
        price=order.order.price,
        confidence_score=order.confidence_score,
        authority_level=order.authority_level,
        status=order.status.value,
        created_at=order.created_at.isoformat(),
        raw_message=order.raw_message,
    )


@app.post("/orders/{order_id}/confirm")
async def confirm_order(order_id: str):
    """Confirm a staged order for execution."""
    if not app_state.stager:
        raise HTTPException(status_code=503, detail="Stager not initialized")

    success = app_state.stager.confirm_order(order_id)
    if not success:
        raise HTTPException(status_code=400, detail="Could not confirm order")

    # In a real implementation, this would trigger EMSX execution
    # For now, simulate execution
    order = app_state.stager.get_order(order_id)
    if order and order.order.price:
        app_state.stager.mark_executed(order_id, order.order.price, "MOCK")
    else:
        # Market order - use mock price
        app_state.stager.mark_executed(order_id, 1.0850, "MOCK")

    return {"status": "confirmed", "order_id": order_id}


@app.post("/orders/{order_id}/reject")
async def reject_order(order_id: str):
    """Reject a staged order."""
    if not app_state.stager:
        raise HTTPException(status_code=503, detail="Stager not initialized")

    success = app_state.stager.reject_order(order_id)
    if not success:
        raise HTTPException(status_code=400, detail="Could not reject order")

    return {"status": "rejected", "order_id": order_id}


@app.post("/orders/{order_id}/cancel")
async def cancel_order(order_id: str):
    """Cancel an order."""
    if not app_state.stager:
        raise HTTPException(status_code=503, detail="Stager not initialized")

    success = app_state.stager.cancel_order(order_id)
    if not success:
        raise HTTPException(status_code=400, detail="Could not cancel order")

    return {"status": "cancelled", "order_id": order_id}


@app.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str):
    """Get conversation state and orders."""
    if not app_state.pipeline or not app_state.stager:
        raise HTTPException(status_code=503, detail="Service not initialized")

    state = app_state.pipeline.get_conversation_state(conversation_id)
    orders = app_state.stager.get_orders_for_conversation(conversation_id)

    return {
        "conversation_id": conversation_id,
        "phase": state.phase.value if state else "unknown",
        "currency_pair": state.currency_pair.value if state and state.currency_pair else None,
        "amount": state.amount if state else None,
        "side": state.side.value if state and state.side else None,
        "bid_price": state.bid_price if state else None,
        "ask_price": state.ask_price if state else None,
        "message_count": len(state.messages) if state else 0,
        "orders": [
            {
                "order_id": o.order_id,
                "status": o.status.value,
                "amount": o.order.amount,
            }
            for o in orders
        ],
    }


@app.post("/conversations/{conversation_id}/quote")
async def set_quote(conversation_id: str, bid: float, ask: float):
    """Set quote prices for a conversation.

    Call this after sending a quote to the client.
    """
    if not app_state.pipeline:
        raise HTTPException(status_code=503, detail="Pipeline not initialized")

    app_state.pipeline.set_quote(conversation_id, bid, ask)
    return {"status": "quote_set", "bid": bid, "ask": ask}


@app.get("/stats", response_model=StatsResponse)
async def get_stats():
    """Get system statistics."""
    if not app_state.stager or not app_state.pipeline:
        raise HTTPException(status_code=503, detail="Service not initialized")

    order_stats = app_state.stager.get_stats()
    active_convos = len(app_state.pipeline.conversations.get_active_conversations())

    return StatsResponse(
        total_orders=order_stats["total"],
        staged=order_stats["staged"],
        confirmed=order_stats["confirmed"],
        executed=order_stats["executed"],
        cancelled=order_stats["cancelled"],
        active_conversations=active_convos,
    )


# =============================================================================
# CLI Entry Point
# =============================================================================

def run_server(host: str = "127.0.0.1", port: int = 8000):
    """Run the dashboard server."""
    import uvicorn
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    run_server()
