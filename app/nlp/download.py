"""Explicitly download only the required files of the approved model."""

from huggingface_hub import snapshot_download

from app.nlp.embeddings import MODEL_DIR, MODEL_ID, MODEL_REVISION


def main() -> None:
    snapshot_download(
        repo_id=MODEL_ID,
        revision=MODEL_REVISION,
        local_dir=MODEL_DIR,
        allow_patterns=["config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json",
                        "special_tokens_map.json", "sentencepiece.bpe.model"],
    )
    print(f"Model saved to {MODEL_DIR}")


if __name__ == "__main__":
    main()
