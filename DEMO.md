# TraderLLM - Live Demo Guide

## 🚀 Quick Start (30 seconds)

1. **Start the server:**
   ```bash
   python -m src.dashboard.app
   ```

2. **Open your browser:**
   ```
   http://localhost:8000
   ```

3. **Try a message:**
   ```
   Can I get a price in 50 yards cable?
   ```

That's it! You should see:
- Message appear in chat feed
- NLP analysis showing intent=RFQ, pair=GBPUSD, amount=50B
- Conversation state updated

## 🎯 Demo Scenarios

### Scenario 1: Simple RFQ
```
You: Can I get a price in 50 yards cable?
```

**What you'll see:**
- Intent: RFQ (Request for Quote)
- Currency Pair: GBPUSD (cable = GBP/USD)
- Amount: 50,000,000,000 (50 yards = 50 billion)
- Action: Wait for price

### Scenario 2: Direct Execution
```
You: I'll buy 100 mio EUR/USD at 1.08
```

**What you'll see:**
- Intent: EXECUTE_AT_PRICE
- Currency Pair: EURUSD
- Amount: 100,000,000 (100 million)
- Side: BUY
- Price: 1.08
- **Order appears in right panel!**

### Scenario 3: Market Order
```
You: Lift the offer
```

**What you'll see:**
- Intent: EXECUTE_MARKET
- Side: BUY (lift = buy the offer)
- Uses accumulated context from previous messages

### Scenario 4: Multi-message Conversation

**Message 1:**
```
You: What's your market in fiber?
```
- Intent: RFQ
- Pair: EURUSD (fiber = EUR/USD)

**Message 2 (dealer response - simulate):**
```
You (as dealer): We're 85/90
```
- Sets quote prices in conversation

**Message 3:**
```
You: I'll take 50 mio
```
- Uses accumulated pair (EURUSD) from message 1
- Uses your quote price (90 = ask)
- Stages complete order!

## 🎨 UI Features to Try

### 1. Chat Panel (Left)
- Type messages in the input box
- Click "Simulate" for auto-generated messages
- Click "Clear" to reset chat

### 2. Analysis Panel (Center)
- Watch NLP analysis in real-time
- See confidence scores (color-coded):
  - Green (High): ≥70%
  - Yellow (Medium): 40-70%
  - Red (Low): <40%
- View extracted entities

### 3. Orders Panel (Right)
- Staged orders appear here automatically
- See authority level badges:
  - Level 3: Auto Execute (≥95% confidence)
  - Level 2: Confirm (70-94%)
  - Level 1: Manual Review (<70%)
- Click "Execute" to confirm
- Click "Reject" to cancel

### 4. Conversation State (Bottom)
- Monitor accumulated entities
- See current phase (IDLE, RFQ, QUOTED, EXECUTING)
- Track conversation context

## 📊 Test Messages

### FX Jargon Tests
```
50 yards cable             → 50B GBP/USD
100 mio fiber              → 100M EUR/USD
25 bucks aussie            → 25M AUD/USD
10 yards loonie            → 10B USD/CAD
```

### Direction Tests
```
lift the offer             → BUY
hit the bid                → SELL
I'll pay                   → BUY
I'll give                  → SELL
yours                      → BUY
mine                       → SELL
```

### Intent Tests
```
Where are you in cable?    → RFQ
Show me 50 mio fiber       → RFQ
Done at 1.08               → EXECUTE
I'll take it               → EXECUTE
Lift the offer             → MARKET
Cancel that                → CANCEL
Nothing done               → CANCEL
Pass                       → CANCEL
```

### Complete Trade Examples
```
I'll buy 100 yards cable at 1.25
I'll sell 50 mio EUR/USD at 1.0850
Done 25 bio fiber at 1.08
Agreed 100 mio aussie at 0.65
```

## 🔧 Advanced Features

### WebSocket Real-time Updates
Open browser console (F12) and watch WebSocket messages:
- `parsing_result`: Every message parsed
- `conversation_update`: State changes
- `order_staged`: New orders

### Synthetic Data Generation
Generate test datasets:
```bash
# 100 random conversations
python scripts/generate_synthetic_data.py -n 100 --output data.json

# Human-readable format
python scripts/generate_synthetic_data.py -n 20 --format text --output demo.txt

# Specific template
python scripts/generate_synthetic_data.py -n 50 --template rfq_execute
```

### API Testing
```bash
# Parse a message
curl -X POST http://localhost:8000/api/parse \
  -H "Content-Type: application/json" \
  -d '{"text":"50 yards cable","conversation_id":"test","sender":"Trader"}'

# Get orders
curl http://localhost:8000/api/orders

# Health check
curl http://localhost:8000/health
```

## 🎭 Demo Script for Presentations

**Opening (30 seconds):**
1. Show the Bloomberg-inspired dashboard
2. Point out the three panels: Chat, Analysis, Orders
3. Mention WebSocket real-time updates

**Core Demo (2 minutes):**

1. **Simple RFQ:**
   - Type: "Can I get a price in 50 yards cable?"
   - Explain: "cable" = GBP/USD, "yards" = billions
   - Show entity extraction: pair, amount

2. **Direct Execute:**
   - Type: "I'll buy 100 mio EUR/USD at 1.08"
   - Show order staging in right panel
   - Point out confidence score and authority level

3. **Market Order:**
   - Type: "Lift the offer"
   - Explain trading jargon
   - Show how it uses context

4. **Simulate Button:**
   - Click "Simulate" a few times
   - Show variety of generated messages

**Closing (30 seconds):**
1. Show conversation state tracking
2. Mention 138 passing tests
3. Highlight synthetic data generation
4. Talk about roadmap (Bloomberg API, ML, Level 3)

## 💡 Pro Tips

1. **Use the Simulate button** to see variety without typing
2. **Try different currency pairs** to see jargon normalization
3. **Build multi-message conversations** to see context tracking
4. **Check the browser console** to see WebSocket messages
5. **Generate synthetic data** for training/testing

## 🐛 Troubleshooting

**Server won't start:**
```bash
# Check if port 8000 is in use
lsof -i :8000

# Use different port
python -m src.dashboard.app --port 8080
```

**WebSocket not connecting:**
- Check browser console for errors
- Make sure you're on http://localhost:8000 (not 127.0.0.1)
- Try refreshing the page

**Orders not staging:**
- Check confidence score (might be too low)
- Ensure all required entities extracted (pair, amount, side)
- Look at "recommended_action" in analysis panel

## 📈 Success Metrics

You'll know it's working when you see:
- ✅ Messages parsed in <10ms
- ✅ Confidence scores shown in real-time
- ✅ Orders appear automatically when complete
- ✅ Conversation state updates live
- ✅ WebSocket connected (green "LIVE" badge)

## 🎥 Video Demo Script

**Hook (5 seconds):**
"Watch how AI parses complex FX trading conversations in real-time"

**Demo (25 seconds):**
1. Type: "Can I get a price in 50 yards cable?"
2. Type: "I'll buy at 1.25"
3. Show order staging
4. Click "Simulate" twice

**Close (5 seconds):**
"Built with FastAPI, WebSockets, and 138 passing tests"

---

## 🚀 Next: Try It Live!

Open http://localhost:8000 and start trading!
