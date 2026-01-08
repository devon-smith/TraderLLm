# TraderLLM - FX Trading NLP Agent

An NLP-powered agent for parsing FX trading conversations from Bloomberg chat and staging orders for execution through Bloomberg EMSX.

![Dashboard](https://img.shields.io/badge/Dashboard-Live-brightgreen) ![Tests](https://img.shields.io/badge/Tests-138%20Passing-success) ![Python](https://img.shields.io/badge/Python-3.11-blue)

## Features

### Core NLP Pipeline
- **Intent Classification**: Detects RFQ, Execute, Cancel, Amend, Market orders
- **Entity Extraction**: Currency pairs, amounts, direction (buy/sell), prices
- **FX Lexicon**: Understands trading jargon (cable, fiber, yards, mio, lift/hit)
- **Confidence Scoring**: Three-level authority system (Level 1/2/3)
- **Conversation State Management**: Multi-message context with phase transitions

### Professional Trading Dashboard
- **Bloomberg Terminal-inspired UI**: Dark theme with professional styling
- **Real-time WebSocket Updates**: Live order staging and conversation tracking
- **Live Chat Feed**: Parse messages in real-time
- **NLP Analysis Panel**: See intent classification and entity extraction
- **Order Management**: Stage, confirm, and reject orders
- **Conversation State Tracking**: Monitor accumulated entities across messages

### Synthetic Data Generation
- **7 Conversation Templates**: RFQ→Execute, RFQ→Cancel, Direct Execute, Market Order, etc.
- **9 Currency Pairs**: EUR/USD, GBP/USD, USD/JPY, AUD/USD, NZD/USD, USD/CAD, USD/CHF, EUR/GBP, GBP/JPY
- **Multiple Lingo Variations**: cable, fiber, aussie, kiwi, yards, mio, bucks, etc.
- **CLI Tool**: Generate datasets in JSON/JSONL/text formats

## Quick Start

### 1. Run the Dashboard

```bash
python -m src.dashboard.app
```

Then open your browser to: **http://localhost:8000**

### 2. Try Some Examples

Type these messages in the chat:

```
Can I get a price in 50 yards cable?
I'll buy 100 mio EUR/USD at 1.08
Lift the offer
What's your market in fiber?
Done at 1.2585
```

Or click **"Simulate"** to auto-generate realistic trading messages.

## Dashboard Features

- **Live Message Feed**: Parse FX trading messages in real-time
- **NLP Analysis**: See intent classification and entity extraction with confidence scores
- **Order Staging**: Automatically stage orders from complete trades
- **Conversation State**: Track accumulated entities across multi-message conversations
- **WebSocket Updates**: Real-time broadcasting of all parsing events

## Synthetic Data Generation

Generate training datasets:

```bash
# Generate 100 conversations in JSON format
python scripts/generate_synthetic_data.py -n 100 --output data.json

# Generate human-readable text format
python scripts/generate_synthetic_data.py -n 50 --format text --output conversations.txt

# Generate with specific template only
python scripts/generate_synthetic_data.py -n 20 --template rfq_execute --output rfq_data.json

# Generate with reproducible seed
python scripts/generate_synthetic_data.py -n 100 --seed 42 --output data.json
```

## Testing

Run all tests (138 total):

```bash
pytest tests/ -v
```

All tests passing ✅

## FX Trading Jargon Supported

### Currency Pairs
- **cable**: GBP/USD
- **fiber/fibre**: EUR/USD
- **aussie**: AUD/USD
- **kiwi**: NZD/USD
- **loonie**: USD/CAD
- **swissy**: USD/CHF
- **gopher**: USD/JPY
- **chunnel**: EUR/GBP
- **guppy**: GBP/JPY

### Size Multipliers
- **yard/yards**: Billion (1,000,000,000)
- **bio/bn**: Billion
- **mio/mm/m**: Million (1,000,000)
- **bucks**: Million
- **k**: Thousand

### Direction Signals
- **Buy**: buy, lift (the offer), take, pay, yours
- **Sell**: sell, hit (the bid), give, mine, offer

### Intent Patterns
- **RFQ**: "price in...", "where are you...", "show me...", "what's your market..."
- **Execute**: "done", "agreed", "confirmed", "I'll take/pay/buy/sell..."
- **Market**: "lift the offer", "hit the bid", "yours", "mine"
- **Cancel**: "nothing done", "pass", "no thanks", "N/D"

## Authority Levels

Based on confidence score:

- **Level 3 (≥95%)**: Auto-execute (autonomous)
- **Level 2 (70-94%)**: Human confirmation required
- **Level 1 (<70%)**: Manual review needed

Current system operates at **Level 2** with plans for Level 3.

## API Reference

### REST Endpoints

#### Parse Message
```http
POST /api/parse
Content-Type: application/json

{
  "text": "Can I get a price in 50 yards cable?",
  "conversation_id": "conv_123",
  "sender": "Trader"
}
```

#### Get Staged Orders
```http
GET /api/orders
```

#### Confirm Order
```http
POST /api/orders/{order_id}/confirm
```

### WebSocket

Connect to `ws://localhost:8000/ws` for real-time updates.

**Message Types:**
- `parsing_result`: NLP analysis of a message
- `conversation_update`: Updated conversation state
- `order_staged`: New order staged for confirmation

## Architecture

```
TraderLLm/
├── src/
│   ├── nlp/                    # NLP pipeline
│   │   ├── fx_lexicon.py       # FX trading jargon normalization
│   │   ├── entities.py         # Entity extraction
│   │   ├── intent.py           # Intent classification
│   │   ├── confidence.py       # Confidence scoring
│   │   ├── context.py          # Conversation state management
│   │   └── pipeline.py         # Main NLP orchestrator
│   ├── orders/                 # Order management
│   │   ├── models.py           # Pydantic data models
│   │   ├── builder.py          # Order builder
│   │   ├── validator.py        # Order validation
│   │   └── stager.py           # Order staging
│   ├── bloomberg/              # Bloomberg integration (mocks)
│   │   ├── ib.py              # Bloomberg IB chat client (mock)
│   │   └── emsx.py            # Bloomberg EMSX execution (mock)
│   ├── data/                   # Synthetic data generation
│   │   └── synthetic_generator.py
│   └── dashboard/              # Web dashboard
│       ├── app.py             # FastAPI server + WebSocket
│       └── static/            # Frontend UI
│           ├── index.html     # Dashboard HTML
│           ├── styles.css     # Bloomberg-style CSS
│           └── app.js         # WebSocket client
├── tests/                     # Test suite (138 tests)
├── scripts/
│   └── generate_synthetic_data.py  # CLI tool
└── README.md
```

## Performance

- **Parse time**: <10ms per message
- **WebSocket latency**: <5ms
- **Synthetic generation**: 100 conversations/second
- **Test coverage**: 138 tests, all passing

## Roadmap

- [x] V1: Core NLP pipeline (rule-based)
- [x] V1: Synthetic data generation
- [x] V1: Professional dashboard UI
- [x] V1: WebSocket real-time updates
- [ ] V2: Machine learning classifier
- [ ] V2: Bloomberg Terminal API integration
- [ ] V2: EMSX execution integration
- [ ] V3: Multi-asset support (beyond FX)
- [ ] V3: Level 3 autonomous execution

---

**Built with:** Python 3.11, FastAPI, Pydantic, WebSockets, pytest
**Inspired by:** Bloomberg Terminal, professional trading platforms
