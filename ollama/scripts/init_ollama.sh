#!/bin/sh
set -eu

OLLAMA_HOST="${OLLAMA_HOST:-http://ollama:11434}"
OLLAMA_MODEL="${OLLAMA_MODEL:-gemma3:4b}"
OLLAMA_FALLBACK_MODEL="${OLLAMA_FALLBACK_MODEL:-llama3.1:8b}"
OLLAMA_PULL_FALLBACK="${OLLAMA_PULL_FALLBACK:-false}"
OLLAMA_WARMUP="${OLLAMA_WARMUP:-true}"
OLLAMA_KEEP_ALIVE="${OLLAMA_KEEP_ALIVE:-10m}"

export OLLAMA_HOST

echo "[ollama-init] Kết nối tới $OLLAMA_HOST"
echo "[ollama-init] Model chính: $OLLAMA_MODEL | Pull fallback: $OLLAMA_PULL_FALLBACK | Warmup: $OLLAMA_WARMUP"

has_model() {
    model_name="$1"
    ollama list | awk 'NR>1 {print $1}' | grep -Fxq "$model_name"
}

pull_if_missing() {
    model_name="$1"
    if [ -z "$model_name" ]; then
        return 0
    fi
    if has_model "$model_name" || has_model "${model_name}:latest"; then
        echo "[ollama-init] Model '$model_name' đã sẵn sàng trong volume."
    else
        echo "[ollama-init] Đang tải model '$model_name'..."
        ollama pull "$model_name"
    fi
}

pull_if_missing "$OLLAMA_MODEL"

if [ "$OLLAMA_PULL_FALLBACK" = "true" ] && [ -n "$OLLAMA_FALLBACK_MODEL" ] && [ "$OLLAMA_FALLBACK_MODEL" != "$OLLAMA_MODEL" ]; then
    pull_if_missing "$OLLAMA_FALLBACK_MODEL"
fi

if [ "$OLLAMA_WARMUP" = "true" ]; then
    echo "[ollama-init] Đang nạp trước '$OLLAMA_MODEL' vào RAM (keep_alive=$OLLAMA_KEEP_ALIVE)..."
    if ! ollama run "$OLLAMA_MODEL" "Chao" --keepalive "$OLLAMA_KEEP_ALIVE" >/dev/null 2>&1; then
        echo "[ollama-init] Cảnh báo: warm-up lần đầu vượt thời gian chờ hoặc đang bận; kiểm tra metadata model..."
        ollama show "$OLLAMA_MODEL" >/dev/null 2>&1 || true
    fi
fi

echo "[ollama-init] Danh sách model hiện có:"
ollama list
echo "[ollama-init] Hoàn tất khởi tạo Ollama Staging."
