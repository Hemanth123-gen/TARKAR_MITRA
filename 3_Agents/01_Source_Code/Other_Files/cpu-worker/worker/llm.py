"""CPU language model: not served through this worker.

The API's inference gateway already falls back to the server's Ollama container (qwen3:1.7b, 4-bit) when the
laptop is offline (backend/app/services/inference_gateway.py).
"""
