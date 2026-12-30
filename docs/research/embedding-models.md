# Embedding models to compare with bge-m3

Researched 2026-12-30. Prices are OpenRouter's list prices on that date.

## Conclusion

Measure three models, and a fourth only if the second is too slow locally:

1. **`bge-m3`**: the baseline. No published result shows it to be weak in Finnish.
2. **`Qwen3-Embedding-8B`, shortened to 1024 dimensions**: the strongest challenger. It has the best Finnish scores among the models that both OpenRouter and Ollama offer, far better English scores, and the same hosted price as `bge-m3`.
3. **`pplx-embed-v1-0.6b`**: the simplest swap. It is natively 1024 dimensions, needs no query instruction and is the cheapest. Finnish is level with `bge-m3`. Running it in Ollama is unproven.
4. **`Qwen3-Embedding-4B`, shortened to 1024**: the fallback for candidate 2. English is nearly as good, Finnish only level with `bge-m3`, and it costs twice as much hosted.

Do not pick `Qwen3-Embedding-0.6B`, although it is often recommended as the small option. It is clearly worse than `bge-m3` in Finnish, and OpenRouter does not list it.

Price does not decide this. Embedding the whole library costs well under a dollar with any of the four. Finnish quality, the effect of shortening, and local speed decide it, and only our own measurement can settle those.

## The candidates

| | bge-m3 | Qwen3-Embedding-8B | Qwen3-Embedding-4B | pplx-embed-v1-0.6b |
| --- | --- | --- | --- | --- |
| Dimensions | 1024 | up to 4096 | up to 2560 | 1024 |
| Can be shortened | Not stated on the card | Yes, 32 to 4096 | Yes, 32 to 2560 | Yes |
| Input length (tokens) | 8,192 | 32K | 32K | 32K |
| Query instruction | None | Recommended | Recommended | None, by design |
| Licence | MIT | Apache 2.0 | Apache 2.0 | MIT |
| OpenRouter, per million tokens | $0.01 | $0.01 (one provider $0.04) | $0.02 | $0.004 |
| Ollama library | Yes, 1.2 GB | Yes: 4.7 GB (Q4), 8.0 GB (Q8), 15 GB (fp16) | Yes: 2.5 GB (Q4), 4.3 GB (Q8), 8.0 GB (fp16) | No; community GGUF only |

Sources: model cards for [bge-m3](https://huggingface.co/BAAI/bge-m3), [Qwen3-Embedding-8B](https://huggingface.co/Qwen/Qwen3-Embedding-8B), [Qwen3-Embedding-4B](https://huggingface.co/Qwen/Qwen3-Embedding-4B) and [pplx-embed-v1-0.6b](https://huggingface.co/perplexity-ai/pplx-embed-v1-0.6b). Prices from [OpenRouter's embedding model list](https://openrouter.ai/api/v1/embeddings/models) and its per-model endpoint lists, such as [the one for Qwen3-Embedding-8B](https://openrouter.ai/api/v1/models/qwen/qwen3-embedding-8b/endpoints). Sizes from Ollama's pages for [bge-m3](https://ollama.com/library/bge-m3) and [qwen3-embedding](https://ollama.com/library/qwen3-embedding/tags). Community GGUF: [mykor/pplx-embed-v1-0.6b-GGUF](https://huggingface.co/mykor/pplx-embed-v1-0.6b-GGUF).

**Query instruction.** Qwen3 wants the query, not the document, written as `Instruct: {task}\nQuery:{query}`. Its card says leaving this out costs about 1% to 5% in retrieval, and advises writing the instruction in English even for other languages.

**Local GPU.** Ollama lists the RX 9070 XT as supported through ROCm on Linux, and offers Vulkan for AMD GPUs too ([GPU docs](https://docs.ollama.com/gpu)). Judged by file size alone, the 8B model at Q4 or Q8 fits in 16 GB, and fp16 at 15 GB leaves almost no room. Nothing was run, so speed is unknown.

## Finnish and English quality

The scores below come from the raw files of the official MTEB results repository, [read at commit dbce146](https://github.com/embeddings-benchmark/results/tree/dbce14638f13459a3abc989a94343ad6f41d2c56/results) (2026-12-27). All are nDCG@10; higher is better.

| Finnish task | bge-m3 | Qwen3-8B | Qwen3-4B | Qwen3-0.6B | pplx-0.6b |
| --- | --- | --- | --- | --- | --- |
| MIRACL, hard negatives | 0.778 | **0.788** | 0.775 | 0.703 | 0.766 |
| Belebele, Finnish to Finnish | 0.933 | **0.977** | 0.937 | 0.854 | 0.942 |
| Belebele, Finnish query, English text | 0.916 | **0.989** | 0.948 | 0.802 | 0.936 |
| Belebele, English query, Finnish text | 0.905 | **0.975** | 0.908 | 0.659 | 0.887 |
| Wikipedia, synthetic queries | 0.918 | **0.927** | 0.919 | 0.867 | 0.924 |

| English task | bge-m3 | Qwen3-8B | Qwen3-4B | Qwen3-0.6B | pplx-0.6b |
| --- | --- | --- | --- | --- | --- |
| MIRACL, hard negatives | 0.577 | **0.604** | 0.596 | 0.518 | 0.575 |
| Belebele | 0.956 | **0.994** | 0.965 | 0.959 | 0.964 |
| SciDocs | 0.163 | **0.327** | 0.314 | 0.244 | 0.228 |
| TREC-COVID | 0.547 | **0.950** | 0.929 | 0.905 | 0.859 |
| NarrativeQA (questions about books and film scripts) | 0.488 | **0.694** | 0.691 | no result | no result |

How far to trust these:

- **The Qwen scores are for full-width vectors.** MTEB registers the models at [4096 and 2560 dimensions, with instructions on](https://github.com/embeddings-benchmark/mteb/blob/main/mteb/models/model_implementations/qwen3_models.py). I found no Finnish scores at 1024. This is the largest gap in the evidence for candidate 2.
- **MIRACL may flatter bge-m3.** Its paper says it was [fine-tuned on MIRACL and Mr. TyDi training data](https://arxiv.org/pdf/2402.03216). What the other models were trained on is mostly unpublished.
- **No Finnish test resembles ours.** They use encyclopaedia and news-style passages. None uses long-form books, highlights or personal notes.
- **The NarrativeQA scores embed whole long texts.** They suit books in subject, but not in chunk size.
- **MTEB runs the original weights.** Ollama's default tags are quantized, and I found no Finnish scores for quantized versions.

One independent study included Finnish: it compared eight models on clinical notes, with retrieval over real Finnish patient records. `Qwen3-Embedding-8B` made no case-level errors in its comparison task, and `multilingual-e5-large` made the most ([University of Jyväskylä record](https://jyx.jyu.fi/jyx/Record/jyx_123456789_113041)). I read the abstract page only, and it does not say whether `bge-m3` was among the eight.

## Models considered and left out

The Finnish column is MIRACL with hard negatives, where `bge-m3` scores 0.778.

| Model | Finnish | Why not |
| --- | --- | --- |
| [harrier-oss-v1-0.6b](https://huggingface.co/microsoft/harrier-oss-v1-0.6b) (MIT, 1024) | 0.751 | Not on OpenRouter or in Ollama's library |
| [Nemotron-3.5-Embed-1B](https://huggingface.co/nvidia/Nemotron-3.5-Embed-1B-BF16) (2048, can be shortened) | 0.754, for the text-only Nemotron 3 version | On OpenRouter at $0.015, but needs a prefix on documents as well as queries, and is not in Ollama's library |
| [EmbeddingGemma 2](https://huggingface.co/google/embeddinggemma-2) (Apache 2.0, 768) | 0.735 | Not on OpenRouter |
| snowflake-arctic-embed-l-v2.0 | 0.766 | Not on OpenRouter; no gain over `bge-m3` |
| multilingual-e5-large | no result | Good on Belebele Finnish (0.957), but OpenRouter limits input to 512 tokens |
| Voyage 4 | 0.709 | Hosted only at this size; costs more; weaker Finnish result |
| OpenAI text-embedding-3-large | 0.728 | Hosted only, 13 times the price, weaker Finnish result |
| Gemini Embedding 2 | none found | Hosted only, 20 times the price. The older gemini-embedding-001 scores 0.775 |
| Cohere Embed 5 | none found | Hosted only, 8 to 12 times the price |

A hosted-only model would also break ADR-0002's rule that development and production use the same model.

**One to remember for context enrichment:** [`pplx-embed-v2-context-0.6b`](https://huggingface.co/perplexity-ai/pplx-embed-v2-context-0.6b) (MIT, 1024 dimensions, $0.02) embeds each chunk with the rest of its document in view. OpenRouter accepts [a list of chunks per document](https://openrouter.ai/docs/api/reference/embeddings) for such models. This is an alternative to writing book and chapter names into the chunk text. I found no Finnish result for it, so it belongs in the context enrichment work, not in this first comparison.

## What a change of model costs

**The embedding bill is negligible.** Assuming 3 to 4 characters per token, 21.1 million characters are roughly 5 to 7 million tokens:

| Model | Whole library, once |
| --- | --- |
| pplx-embed-v1-0.6b | $0.02 to $0.03 |
| bge-m3, Qwen3-Embedding-8B | $0.05 to $0.07 |
| Qwen3-Embedding-4B | $0.11 to $0.14 |

Overlapping chunks or added context raise this in proportion.

**The code changes are the real cost.** From reading the current code:

| Change | Needed for | Why |
| --- | --- | --- |
| Shorten vectors to 1024 | Both Qwen models | The client sends no `dimensions`, so a wider vector fails its length check |
| Tell queries from documents | Both Qwen models | `embed(texts)` is one method for both, so there is nowhere to add the query instruction |
| Filter searches by model | Any swap at 1024 | `SemanticSearchQuery` does not check `model_name`. During a backfill, old and new vectors would be ranked together and the scores would mean nothing |
| Migration and index rebuild | Any width other than 1024 | The column is `vector(1024)` |
| Run the backfill | Any swap | A stored model name that differs makes a row stale. Each user starts their own backfill |

The third row is a gap today: a swap between two 1024-dimension models gives no error, only wrong results until the backfill ends.

**Keep 1024 dimensions.** It avoids the migration, and pgvector's HNSW index takes [at most 2,000 dimensions for `vector`, or 4,000 for `halfvec`](https://github.com/pgvector/pgvector#hnsw). Qwen3-8B at its full 4096 would fit neither.

**Shorten in our own client.** OpenRouter's API has a [`dimensions` field](https://openrouter.ai/openapi.json), but its per-model data does not say whether the Qwen providers honour it. Ollama [supports `dimensions`](https://docs.ollama.com/api/openai-compatibility). Keeping the first 1024 values and normalizing again is what shortening means for these models, and doing it ourselves gives the same result everywhere.

**Pin the hosted provider.** OpenRouter routes Qwen3-8B to several providers that run it at different precision (bf16, fp8, or not stated). Stored vectors and query vectors should come from the same one. OpenRouter's `provider` field [controls this](https://openrouter.ai/docs/api/reference/embeddings).

## Must book text and the user's own content share a model?

**Yes, if one similarity score is to rank them together.** Each model has its own vector space, so distances from two models cannot be compared. The exceptions are families built to share a space: the 0.6B and 9B `pplx-embed-v2-context` models, for example, [share a 1024-dimension space](https://huggingface.co/perplexity-ai/pplx-embed-v2-context-0.6b).

**No, if the lists are merged some other way.** Two models could each produce a ranked list, merged by rank or by a reranker. That costs two query embeddings per search and two models to run, and nothing found here suggests a gain.

Recommendation: one model for everything. Separate tables are fine, since sharing a model does not mean sharing a table.

One model does not make the ranking fair by itself. A one-sentence Highlight and a long stretch of book text may score differently for the same relevance. That is my inference, and worth checking in the measurement.

## What to measure

1. Finnish questions, English questions, and questions in one language about books in the other. Report each separately, since an average would hide a Finnish regression.
2. Qwen3-8B at 4096 and at 1024, to see what shortening costs.
3. Qwen3-8B with and without the query instruction.
4. Qwen3-8B at Q8 in Ollama against the hosted version, plus its local speed.
5. Whether `pplx-embed-v1-0.6b` gives the same vectors in Ollama as on OpenRouter. If it does not, drop it.
6. Related Content, which compares two stored documents and never sends a query, so an instruction-tuned model may behave differently there.

The hosted runs need the OpenRouter key, so they need the user's approval first. The cost is cents.
