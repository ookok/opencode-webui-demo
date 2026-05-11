class StreamClient {
    constructor(options = {}) {
        this.baseDelay = options.baseDelay || 1000;
        this.maxRetries = options.maxRetries || 5;
        this.onChunk = options.onChunk || (() => {});
        this.onStatus = options.onStatus || (() => {});
        this.onError = options.onError || (() => {});
        this.onComplete = options.onComplete || (() => {});

        this.retryCount = 0;
        this.controller = null;
        this.receivedLength = 0;
        this.sessionId = null;
        this.url = options.url || '/chat/stream';
        this._stopped = false;
    }

    async connect(payload) {
        if (this._stopped) return;
        if (this.retryCount >= this.maxRetries) {
            this.onStatus('failed');
            return;
        }

        this.controller = new AbortController();
        const headers = {
            'Content-Type': 'application/json',
        };
        if (this.sessionId) {
            headers['X-Session-ID'] = this.sessionId;
            headers['X-Received-Length'] = this.receivedLength.toString();
        }

        try {
            const response = await fetch(this.url, {
                method: 'POST',
                headers,
                body: JSON.stringify(payload),
                signal: this.controller.signal,
            });

            if (!response.ok) throw new Error(`HTTP ${response.status}`);

            this.retryCount = 0;
            this.onStatus('streaming');
            await this._processStream(response.body);
            if (this.onComplete) this.onComplete();

        } catch (error) {
            if (error.name === 'AbortError') return;
            this.retryCount++;
            this.onStatus('reconnecting');
            const delay = this.baseDelay * Math.pow(2, this.retryCount - 1);
            setTimeout(() => this.connect(payload), delay);
        }
    }

    async _processStream(body) {
        const reader = body.getReader();
        const decoder = new TextDecoder();

        while (true) {
            let result;
            try {
                result = await reader.read();
            } catch {
                break;
            }
            const { done, value } = result;
            if (done) break;

            const chunk = decoder.decode(value, { stream: true });
            this.receivedLength += chunk.length;
            this.onChunk(chunk);
        }
    }

    stop() {
        this._stopped = true;
        if (this.controller) {
            this.controller.abort();
        }
    }

    reset() {
        this.retryCount = 0;
        this.receivedLength = 0;
        this.sessionId = null;
        this._stopped = false;
    }
}
