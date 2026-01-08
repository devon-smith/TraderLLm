// ============================================================================
// FX Trading Agent Dashboard - Main Application
// ============================================================================

class TradingDashboard {
    constructor() {
        this.ws = null;
        this.conversationId = this.generateConversationId();
        this.orderCount = 0;
        this.messageCount = 0;

        this.init();
    }

    generateConversationId() {
        return `conv_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
    }

    init() {
        console.log('🚀 Initializing Trading Dashboard...');
        this.setupEventListeners();
        this.connectWebSocket();
        this.showToast('Dashboard Ready', 'System initialized successfully', 'success');
    }

    // ========================================================================
    // WebSocket Connection
    // ========================================================================

    connectWebSocket() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws`;

        console.log(`📡 Connecting to WebSocket: ${wsUrl}`);

        try {
            this.ws = new WebSocket(wsUrl);

            this.ws.onopen = () => {
                console.log('✅ WebSocket connected');
                this.updateStatus('active');
            };

            this.ws.onmessage = (event) => {
                const data = JSON.parse(event.data);
                this.handleWebSocketMessage(data);
            };

            this.ws.onerror = (error) => {
                console.error('❌ WebSocket error:', error);
                this.updateStatus('error');
            };

            this.ws.onclose = () => {
                console.log('🔌 WebSocket disconnected');
                this.updateStatus('disconnected');
                // Attempt reconnection after 3 seconds
                setTimeout(() => this.connectWebSocket(), 3000);
            };
        } catch (error) {
            console.error('Failed to establish WebSocket connection:', error);
            this.updateStatus('error');
        }
    }

    handleWebSocketMessage(data) {
        console.log('📥 Received WebSocket message:', data);

        switch (data.type) {
            case 'order_staged':
                this.addOrderCard(data.order);
                this.showToast('Order Staged',
                    `${data.order.side} ${data.order.amount} ${data.order.pair}`,
                    'success');
                break;
            case 'conversation_update':
                this.updateConversationState(data.state);
                break;
            case 'parsing_result':
                // Skip - card already added from API response in parseMessage()
                break;
            case 'quote_received':
                this.displayQuote(data.quote);
                break;
            default:
                console.log('Unknown message type:', data.type);
        }
    }

    updateStatus(status) {
        const badge = document.getElementById('statusBadge');
        const dot = badge.querySelector('.status-dot');

        badge.className = 'status-badge';
        dot.className = 'status-dot';

        switch (status) {
            case 'active':
                badge.classList.add('status-active');
                dot.classList.add('status-active');
                badge.querySelector('span:last-child').textContent = 'LIVE';
                break;
            case 'disconnected':
                dot.style.background = 'var(--status-warning)';
                badge.querySelector('span:last-child').textContent = 'OFFLINE';
                break;
            case 'error':
                dot.style.background = 'var(--status-error)';
                badge.querySelector('span:last-child').textContent = 'ERROR';
                break;
        }
    }

    // ========================================================================
    // Event Listeners
    // ========================================================================

    setupEventListeners() {
        // Chat form submission
        const chatForm = document.getElementById('chatForm');
        chatForm.addEventListener('submit', (e) => {
            e.preventDefault();
            this.sendMessage();
        });

        // Simulate button
        const simulateBtn = document.getElementById('simulateBtn');
        simulateBtn.addEventListener('click', () => this.simulateConversation());

        // Clear buttons
        document.getElementById('clearChat').addEventListener('click', () => {
            this.clearChat();
        });

        document.getElementById('clearOrders').addEventListener('click', () => {
            this.clearOrders();
        });

        // Modal controls
        document.getElementById('modalClose').addEventListener('click', () => {
            this.closeModal();
        });

        document.getElementById('modalCancel').addEventListener('click', () => {
            this.closeModal();
        });

        // Click outside modal to close
        document.getElementById('orderModal').addEventListener('click', (e) => {
            if (e.target.id === 'orderModal') {
                this.closeModal();
            }
        });
    }

    // ========================================================================
    // Message Handling
    // ========================================================================

    async sendMessage() {
        const input = document.getElementById('messageInput');
        const text = input.value.trim();

        if (!text) return;

        // Clear input
        input.value = '';

        // Add to chat
        this.addChatMessage('Trader', text);

        // Parse message
        await this.parseMessage(text);
    }

    async parseMessage(text) {
        try {
            const response = await fetch('/api/parse', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    text: text,
                    conversation_id: this.conversationId,
                    sender: 'Trader',
                }),
            });

            const result = await response.json();
            console.log('📊 Parse result:', result);

            // Add analysis card
            this.addAnalysisCard(result);

            // Update conversation state
            if (result.conversation_state) {
                this.updateConversationState(result.conversation_state);
            }

            // Handle staged order
            if (result.staged_order) {
                this.addOrderCard(result.staged_order);
            }


        } catch (error) {
            console.error('Error parsing message:', error);
            this.showToast('Error', 'Failed to parse message', 'error');
        }
    }

    async simulateConversation() {
        const templates = [
            "Can I get a price in 50 yards cable?",
            "What's your market in fiber?",
            "I'll buy 100 mio EUR/USD at 1.08",
            "Show me 25 mio aussie",
            "Lift the offer",
            "Done at 1.2585",
            "Where are you in dollar yen?",
            "I'll take 10 yards at 85",
        ];

        const randomMessage = templates[Math.floor(Math.random() * templates.length)];

        document.getElementById('messageInput').value = randomMessage;
        await this.sendMessage();
    }

    // ========================================================================
    // UI Updates
    // ========================================================================

    addChatMessage(sender, text) {
        const container = document.getElementById('chatContainer');

        // Remove welcome message if present
        const welcome = container.querySelector('.chat-welcome');
        if (welcome) {
            welcome.remove();
        }

        const messageDiv = document.createElement('div');
        messageDiv.className = 'chat-message';

        const time = new Date().toLocaleTimeString('en-US', {
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit'
        });

        messageDiv.innerHTML = `
            <div class="chat-message-header">
                <span class="chat-sender">${sender}</span>
                <span class="chat-time">${time}</span>
            </div>
            <div class="chat-content">${this.escapeHtml(text)}</div>
        `;

        container.appendChild(messageDiv);
        container.scrollTop = container.scrollHeight;
    }

    addAnalysisCard(result) {
        const container = document.getElementById('analysisContainer');

        // Remove welcome message if present
        const welcome = container.querySelector('.analysis-welcome');
        if (welcome) {
            welcome.remove();
        }

        const cardDiv = document.createElement('div');
        cardDiv.className = 'analysis-card';

        // Handle both API response (intent as string) and WebSocket (intent as object)
        const intentValue = typeof result.intent === 'string' 
            ? result.intent 
            : (result.intent?.intent || 'unknown');
        const entities = result.entities || {};
        const pair = entities.currency_pair || '-';
        const amount = entities.amount ? this.formatAmount(entities.amount) : '-';
        const side = entities.side || '-';
        // Use quote_bid/quote_ask from API response if available
        const price = (result.quote_bid && result.quote_ask) 
            ? `${result.quote_bid} / ${result.quote_ask}`
            : (entities.price || entities.bid_price || entities.ask_price || '-');

        cardDiv.innerHTML = `
            <div class="analysis-message">"${this.escapeHtml(result.original_text || result.raw_message || '')}"</div>
            <div class="analysis-section">
                <div class="analysis-section-title">Intent</div>
                <div class="intent-badge">
                    ${this.getIntentEmoji(intentValue)} ${(intentValue || 'unknown').toUpperCase()}
                </div>
            </div>
            <div class="analysis-section">
                <div class="analysis-section-title">Extracted Entities</div>
                <div class="entity-grid">
                    <div class="entity-item">
                        <div class="entity-label">Pair</div>
                        <div class="entity-value ${pair === '-' ? 'empty' : ''}">${pair}</div>
                    </div>
                    <div class="entity-item">
                        <div class="entity-label">Amount</div>
                        <div class="entity-value ${amount === '-' ? 'empty' : ''}">${amount}</div>
                    </div>
                    <div class="entity-item">
                        <div class="entity-label">Side</div>
                        <div class="entity-value ${side === '-' ? 'empty' : ''}">${side}</div>
                    </div>
                    <div class="entity-item">
                        <div class="entity-label">Price</div>
                        <div class="entity-value ${price === '-' ? 'empty' : ''}">${price}</div>
                    </div>
                </div>
            </div>
        `;

        container.appendChild(cardDiv);
        container.scrollTop = container.scrollHeight;
    }

    addOrderCard(order) {
        const container = document.getElementById('ordersContainer');

        // Remove welcome message if present
        const welcome = container.querySelector('.orders-welcome');
        if (welcome) {
            welcome.remove();
        }

        this.orderCount++;
        document.getElementById('orderCount').textContent = this.orderCount;

        const cardDiv = document.createElement('div');
        cardDiv.className = `order-card ${order.side === 'SELL' ? 'order-sell' : ''}`;
        cardDiv.dataset.orderId = order.order_id || `order_${this.orderCount}`;

        const authorityLevel = this.getAuthorityLevel(order.confidence || 0);

        cardDiv.innerHTML = `
            <div class="order-header">
                <div class="order-pair">${order.pair || order.currency_pair}</div>
                <div class="order-side ${order.side.toLowerCase()}">${order.side}</div>
            </div>
            <div class="order-details">
                <div class="order-detail">
                    <div class="order-detail-label">Amount</div>
                    <div class="order-detail-value">${this.formatAmount(order.amount)}</div>
                </div>
                <div class="order-detail">
                    <div class="order-detail-label">Price</div>
                    <div class="order-detail-value">${order.price || 'MARKET'}</div>
                </div>
            </div>
            <div class="order-authority">
                <span class="authority-level">Authority Level</span>
                <span class="authority-badge authority-level-${authorityLevel.level}">
                    Level ${authorityLevel.level} - ${authorityLevel.name}
                </span>
            </div>
            <div class="order-actions">
                <button class="btn" onclick="dashboard.rejectOrder('${order.order_id}')">
                    Reject
                </button>
                <button class="btn btn-primary" onclick="dashboard.confirmOrder('${order.order_id}')">
                    Execute
                </button>
            </div>
        `;

        container.insertBefore(cardDiv, container.firstChild);

        this.showToast('Order Staged',
            `${order.side} ${this.formatAmount(order.amount)} ${order.pair}`,
            'success');
    }

    updateConversationState(state) {
        document.getElementById('statePhase').textContent = state.phase || 'IDLE';
        document.getElementById('statePair').textContent = state.accumulated_entities?.currency_pair || '-';
        document.getElementById('stateAmount').textContent = state.accumulated_entities?.amount
            ? this.formatAmount(state.accumulated_entities.amount)
            : '-';
        document.getElementById('stateSide').textContent = state.accumulated_entities?.side || '-';
        document.getElementById('statePrice').textContent = state.accumulated_entities?.price || '-';
        document.getElementById('stateIntent').textContent = state.last_intent || '-';
    }

    displayQuote(quote) {
        // Store the quote for updating NLP analysis cards
        this.lastQuote = quote;
        
        // Update the most recent NLP analysis card's price field
        const container = document.getElementById('analysisContainer');
        const lastCard = container.querySelector('.analysis-card:last-child');
        if (lastCard) {
            const priceField = lastCard.querySelector('.entity-item:last-child .entity-value');
            if (priceField) {
                priceField.textContent = `${quote.bid} / ${quote.ask}`;
                priceField.classList.remove('empty');
            }
        }
        
        // Update price in conversation state
        document.getElementById('statePrice').textContent = `${quote.bid} / ${quote.ask}`;
    }

    clearChat() {
        const container = document.getElementById('chatContainer');
        container.innerHTML = `
            <div class="chat-welcome">
                <div class="welcome-icon">💬</div>
                <h3>Ready to Parse</h3>
                <p>Enter a message below or click "Simulate" to generate synthetic conversations</p>
            </div>
        `;
        this.messageCount = 0;
    }

    clearOrders() {
        const container = document.getElementById('ordersContainer');
        container.innerHTML = `
            <div class="orders-welcome">
                <div class="welcome-icon">📊</div>
                <h3>No Orders Yet</h3>
                <p>Orders will appear here as they are staged for execution</p>
            </div>
        `;
        this.orderCount = 0;
        document.getElementById('orderCount').textContent = '0';
        this.showToast('Orders Cleared', 'All staged orders removed', 'info');
    }

    // ========================================================================
    // Order Actions
    // ========================================================================

    confirmOrder(orderId) {
        const orderCard = document.querySelector(`[data-order-id="${orderId}"]`);
        if (!orderCard) return;

        // Extract order details
        const pair = orderCard.querySelector('.order-pair').textContent;
        const side = orderCard.querySelector('.order-side').textContent;
        const amount = orderCard.querySelector('.order-detail-value').textContent;
        const price = orderCard.querySelectorAll('.order-detail-value')[1].textContent;

        this.showToast('Order Executed',
            `${side} ${amount} ${pair} @ ${price}`,
            'success');

        // Remove order card
        orderCard.remove();
        this.orderCount--;
        document.getElementById('orderCount').textContent = this.orderCount;

        // Check if we need to show welcome message
        const container = document.getElementById('ordersContainer');
        if (container.children.length === 0) {
            this.clearOrders();
        }
    }

    rejectOrder(orderId) {
        const orderCard = document.querySelector(`[data-order-id="${orderId}"]`);
        if (!orderCard) return;

        this.showToast('Order Rejected', 'Order cancelled', 'warning');

        orderCard.remove();
        this.orderCount--;
        document.getElementById('orderCount').textContent = this.orderCount;

        const container = document.getElementById('ordersContainer');
        if (container.children.length === 0) {
            this.clearOrders();
        }
    }

    // ========================================================================
    // Modal
    // ========================================================================

    showModal(content) {
        const modal = document.getElementById('orderModal');
        const body = document.getElementById('modalBody');
        body.innerHTML = content;
        modal.classList.add('active');
    }

    closeModal() {
        const modal = document.getElementById('orderModal');
        modal.classList.remove('active');
    }

    // ========================================================================
    // Toasts
    // ========================================================================

    showToast(title, message, type = 'info') {
        const container = document.getElementById('toastContainer');

        const toast = document.createElement('div');
        toast.className = `toast ${type}`;

        toast.innerHTML = `
            <div class="toast-content">
                <div class="toast-title">${this.escapeHtml(title)}</div>
                <div class="toast-message">${this.escapeHtml(message)}</div>
            </div>
        `;

        container.appendChild(toast);

        // Auto-remove after 4 seconds
        setTimeout(() => {
            toast.style.animation = 'slideOutRight 0.3s ease-out';
            setTimeout(() => toast.remove(), 300);
        }, 4000);
    }

    // ========================================================================
    // Utility Functions
    // ========================================================================

    formatAmount(amount) {
        if (!amount) return '-';

        const num = parseFloat(amount);

        if (num >= 1_000_000_000) {
            return `${(num / 1_000_000_000).toFixed(1)}B`;
        } else if (num >= 1_000_000) {
            return `${(num / 1_000_000).toFixed(1)}M`;
        } else if (num >= 1_000) {
            return `${(num / 1_000).toFixed(1)}K`;
        }

        return num.toLocaleString();
    }

    getAuthorityLevel(confidence) {
        if (confidence >= 0.95) {
            return { level: 3, name: 'Auto Execute' };
        } else if (confidence >= 0.7) {
            return { level: 2, name: 'Confirm' };
        } else {
            return { level: 1, name: 'Manual Review' };
        }
    }

    getIntentEmoji(intent) {
        if (!intent) return '📋';
        const emojis = {
            'rfq': '💰',
            'execute': '✅',
            'execute_at_price': '✅',
            'execute_market': '⚡',
            'cancel': '❌',
            'amend': '✏️',
            'query': '❓',
            'greeting': '👋',
            'confirm': '✔️',
            'unclear': '❔',
        };
        return emojis[intent.toLowerCase()] || '📋';
    }

    escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
}

// Initialize dashboard when DOM is ready
let dashboard;
document.addEventListener('DOMContentLoaded', () => {
    dashboard = new TradingDashboard();
});

// Add slide out animation
const style = document.createElement('style');
style.textContent = `
    @keyframes slideOutRight {
        from {
            opacity: 1;
            transform: translateX(0);
        }
        to {
            opacity: 0;
            transform: translateX(100px);
        }
    }
`;
document.head.appendChild(style);
