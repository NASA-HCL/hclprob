"""Download the optional CPU model once. The application itself operates offline."""
from fastembed import TextEmbedding

from ticket_assistant.engine import CACHE, MODEL


if __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    model = TextEmbedding(model_name=MODEL, cache_dir=str(CACHE), threads=2)
    vector = next(model.embed(["VPN sign-in problem"]))
    print(f"Verified {MODEL}: {len(vector)} dimensions")
    (CACHE / "ready").touch()
