set -eu

: "${OLLAMA_MODEL:?OLLAMA_MODEL is required}"

echo "[ollama-bootstrap] Pulling ${OLLAMA_MODEL}..."
attempt=1
until ollama pull "${OLLAMA_MODEL}"; do
    if [ "${attempt}" -ge 3 ]; then
        echo "[ollama-bootstrap] Pull failed after 3 attempts, giving up."
        exit 1
    fi
    attempt=$((attempt + 1))
    echo "[ollama-bootstrap] Pull failed, retrying in 10s (attempt ${attempt}/3)..."
    sleep 10
done

echo "[ollama-bootstrap] Warmup..."
if timeout 120 ollama run "${OLLAMA_MODEL}" "ok"; then
    echo "[ollama-bootstrap] Warmup completed."
else
    echo "[ollama-bootstrap] Warning: warmup failed, continuing."
fi

echo "[ollama-bootstrap] Model ready."