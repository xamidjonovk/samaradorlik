"""Task response relevance analysis (samaradorlik-6fo).

Async multimodal Gemini scoring of a submitted TaskResponse against its task
context. Reuses the audio domain's Files-API patterns (upload, poll ≤180s,
retry 4× on 429/5xx, transient/permanent sentinels).
"""
