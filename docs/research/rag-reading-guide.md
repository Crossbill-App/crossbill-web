# A reading guide to building a good RAG system

Compiled in December 2026. RAG, retrieval-augmented generation, means searching
for relevant text and giving it to a language model to answer from.

## Conclusion

**If you read only three things**, read these. They take about half an hour.

1. [Anthropic, Contextual Retrieval](https://www.anthropic.com/research/contextual-retrieval):
   the whole pipeline in one article.
2. [Hamel Husain, How should I approach evaluating my RAG system?](https://hamel.dev/blog/posts/evals-faq/):
   how to know whether it works. Read that one answer, not the whole page.
3. [Jason Liu, There Are Only 6 RAG Evals](https://jxnl.co/writing/2025/05/19/there-are-only-6-rag-evals/):
   which part to blame when it does not.

Then run experiment 1 below. After that, read whichever part matches the decision
in front of you. The parts are in the order the decisions come up.

Two habits help with everything in this field:

- **Ask what text the result was measured on.** Most studies use Wikipedia, web
  pages or company documents. Few use whole books, and almost none Finnish.
- **Ask who measured it.** A vendor's benchmark is a good idea to test, not proof.

Times are given only where the source states one or its words could be counted,
at 200 words a minute. For papers, the page count includes references and
appendices. "Read" says which part is worth your time.

## Part 1: The basics

### 1. Embeddings: What they are and why they matter

[Simon Willison, 2023](https://simonwillison.net/2023/Oct/23/embeddings/).
About 5,000 words, 25 minutes. Or a 38-minute video.

- **Teaches:** what an embedding is, how similarity search works, and a small
  question-answering system built on it, with code. Skip it if this is familiar.
- **Still current?** The ideas are. The models it names are old.
- **Helps with:** background for every ticket.

### 2. Speech and Language Processing, chapter 11: Information Retrieval and RAG

[Jurafsky and Martin, draft of August 2026](https://web.stanford.edu/~jurafsky/slp3/11.pdf).
25 pages.

- **Teaches:** the vocabulary that the rest assumes: term weighting and BM25,
  precision and recall, ranked evaluation, dense retrieval, RAG. It is a textbook,
  so it explains rather than sells.
- **Read:** all of it, slowly. It is the best investment on this list.
- **Helps with:** #1549 (questions and judging), #1550 (chunking and search).

### 3. Contextual Retrieval

[Anthropic, 2024](https://www.anthropic.com/research/contextual-retrieval).
About 2,400 words, 12 minutes.

- **Teaches:** how chunking, added context, lexical search, rank fusion and
  reranking fit together, with the gain from each step. It also says when to skip
  search and put everything in the prompt.
- **Be careful:** the numbers are the vendor's own, and prices have changed.
- **Helps with:** #1550, #1557 (what to measure).

## Part 2: Evaluation, before you build

Read this before choosing techniques. Without it every variant looks plausible.

### 4. How should I approach evaluating my RAG system?

[Hamel Husain's evaluation FAQ](https://hamel.dev/blog/posts/evals-faq/). The
answer itself is about 500 words, 3 minutes. The whole page is about 19,000 words.

- **Teaches:** test search first, on its own, with recall and precision. Then test
  answers. Have a model write questions from your own text, which gives you a test
  set without labelling by hand. Check a model judge against your own judgement
  before trusting it.
- **Also read there:** the answers on synthetic data, on how many examples you
  need, and on pass/fail judgements.
- **Helps with:** #1549, and directly with keeping manual work small.

### 5. There Are Only 6 RAG Evals

[Jason Liu, 2025](https://jxnl.co/writing/2025/05/19/there-are-only-6-rag-evals/).
8 minutes, as stated on the page.

- **Teaches:** every failure is a broken link between question, retrieved text and
  answer. Useful for naming what went wrong.
- **Helps with:** #1549, #1552 (citations).

### 6. UMBRELA: a model as relevance judge

[Upadhyay and others, 2024](https://arxiv.org/pdf/2406.06519). 5 pages.

- **Teaches:** how to have a model grade relevance on a fixed scale, with a prompt
  you can reuse, and how closely that follows human judges.
- **Be careful:** tested on web search collections, not books.
- **Helps with:** #1549, #1556 (extending the lab).

## Part 3: Chunking and enrichment

### 7. Evaluating Chunking Strategies

[Chroma, 2024](https://www.trychroma.com/research/evaluating-chunking).
A long page. [Code](https://github.com/brandonstarxel/chunking_evaluation) is
available.

- **Teaches:** how to score chunking by *which words* of the answer were returned,
  instead of which chunk. The same questions then work for every chunk size. Take
  the method; it matters more here than the ranking.
- **Read:** up to the results. Skip the appendices.
- **Helps with:** #1549, #1556.

### 8. Beyond Chunk-Then-Embed

[2026](https://arxiv.org/html/2602.16974v1). About 7,500 words, 40 minutes.

- **Teaches:** the best chunking depends on whether you search inside one document
  or across many. It measured on 100 whole books, which is rare.
- **Read:** the introduction and the results on GutenQA, the book collection.
- **Helps with:** #1550, #1557.

### 9. Does Document Structure Help Dense Retrieval?

[2026](https://arxiv.org/pdf/2610.10170). 21 pages.

- **Teaches:** two things. Cutting at section boundaries helps more than adding
  text to chunks. And how to run a fair experiment: it uses a *shuffled* heading
  path as a placebo, to prove that the heading's meaning did the work.
- **Read:** the introduction, which holds all the findings, and the results table.
- **Be careful:** Wikipedia and research papers, English only.
- **Helps with:** #1550, #1558 (data model).

## Part 4: Embedding models

### 10. The papers behind the two candidates

[BGE-M3](https://arxiv.org/html/2402.03216v4) (18 pages) and
[Qwen3 Embedding](https://arxiv.org/html/2506.05176v3) (14 pages).

- **Teaches:** BGE-M3 makes three kinds of vector from one text: dense, word-level
  sparse and one per token. Its results table has a **Finnish column**. Qwen3 takes
  an instruction with the query and lets you choose the vector's length.
- **Read:** in BGE-M3, the introduction and the multilingual results. In Qwen3, the
  model table and the main results.
- **Be careful:** each paper is written by the model's makers. The Qwen3 paper
  reports averages over many languages and has no Finnish figure.
- **Helps with:** #1551 (embedding models).

## Part 5: Hybrid search and the database

### 11. pgvector's documentation

[README](https://github.com/pgvector/pgvector), about 5,000 words in all.

- **Teaches:** why a filter can make an approximate index return too few rows, how
  iterative scans fix that, and when an ordinary index is the better choice.
- **Read:** the sections on HNSW, filtering and hybrid search, and the 1.0 upgrade notes.
- **Still current?** Yes. Version 1.0.0 came out on 8 December 2026, so check that
  what you read matches the version you run.
- **Helps with:** #1558, #1559 (the search tool).

### 12. Combining two rankings

[Reciprocal Rank Fusion](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf),
2009, 2 pages. Then, if you want more,
[An Analysis of Fusion Functions](https://arxiv.org/pdf/2210.11934), 36 pages.

- **Teaches:** the first gives a formula that fits in one line of code. The second
  shows that a weighted sum of scores can beat it with a few labelled queries.
- **Read:** all of the first; the abstract and introduction of the second.
- **Pair with:** PostgreSQL's page on
  [ranking search results](https://www.postgresql.org/docs/current/textsearch-controls.html),
  which explains what its built-in ranking does not do.
- **Helps with:** #1550, #1557.

## Part 6: Reranking

### 13. Retrieve and Re-Rank

[Sentence Transformers documentation](https://www.sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html).
The page's text is about 2,400 words at most, 12 minutes.

- **Teaches:** why a slow model that reads question and text together ranks better
  than comparing vectors, and why it only sees the best candidates.
- **Follow with:** the abstract of
  [Drowning in Documents](https://arxiv.org/html/2411.11767v1), which shows that
  giving a reranker too many candidates makes results worse.
- **Helps with:** #1557, and the open question of acceptable delay in the chat.

## Part 7: Citations and the search tool

### 14. Citations in practice

[Search results as cited sources](https://platform.claude.com/docs/en/build-with-claude/search-results),
Claude API documentation.

- **Teaches:** how a tool can return search results so that the reply points to the
  exact text behind each claim. Read it for the design even if you use another
  model: each result has a source, a title and separately citable blocks.
- **Helps with:** #1552, #1560 (citation prototype).

### 15. Why a citation can still be wrong

[Correctness is not Faithfulness in RAG Attributions](https://arxiv.org/pdf/2412.18004),
2024, 19 pages.

- **Teaches:** a cited text can support a claim although the model did not use it.
  The authors found up to 57% of citations unfaithful in their test.
- **Read:** the introduction and the definition of faithfulness.
- **Older companion:** [ALCE](https://arxiv.org/pdf/2305.14627), 24 pages, which
  defined how to measure citation quality. Its models are from 2023.
- **Helps with:** #1552, #1549.

### 16. Writing effective tools for agents

[Anthropic](https://www.anthropic.com/research/writing-tools-for-agents).
About 3,300 words, 17 minutes.

- **Teaches:** the search is a tool the model chooses to call. Its name, parameters
  and the amount of text it returns shape the answer. It also covers testing tools
  with realistic tasks.
- **Pair with:** the
  [Pydantic AI RAG example](https://pydantic.dev/docs/ai/examples/data-analytics/rag/),
  which uses pgvector.
- **Helps with:** #1559.

## What to skip for now

- **General "RAG framework" tutorials.** They hide the steps you want to learn.
- **Graph-based RAG and summary trees.** They add a costly build step. In
  [a later comparison](https://arxiv.org/pdf/2506.03989), plain search over original
  text, given back in document order, matched or beat more complex pipelines.
- **Fine-tuning an embedding model.** It needs training data we do not have.

## Experiments for semantic-lab

Each one teaches a single idea. The first three use content the lab already has.
The last two need Book text in the lab, which is #1556.

**1. Look before you measure.** Pick ten real queries. Read the top ten results of
the baseline and write one word beside each bad one: *wrong topic*, *wrong Book*,
*too short*, *right word but wrong sense*. Count the words.
*Teaches:* what actually fails. This decides which later experiment matters.

**2. Add a breadcrumb.** Embed each Highlight and Chapter Digest again as
"Book title, Chapter title, text". Then repeat with another Book's title and
Chapter as a placebo.
*Teaches:* enrichment, and how a placebo separates meaning from noise. Also watch
how many results come from the same Book.
*Expect:* similarity scores move, so ignore score cut-offs in this run. Show the
judge the same text in every variant.

**3. Add words to vectors.** Rank the same content with Postgres full-text search,
using the Finnish or English configuration by language. Combine it with the
baseline by reciprocal rank fusion.
*Teaches:* what each method finds that the other misses. Compare queries with names
against queries about ideas, and look at Finnish queries on their own.

**4. Change only the chunk size.** Take three Books: one English non-fiction, one
English novel, one Finnish. Cut each into merged paragraphs of about 200, 400 and
800 tokens. Have a model write 20 questions per Book, each with the exact place of
its answer. Measure how much of the answer comes back in the first 4,000 tokens.
*Teaches:* chunking, and why sizes must be compared at an equal amount of text. Run
it a second time counting the top five chunks instead, and see the winner change.

**5. Search against reading everything.** Ask the same 20 questions about one Book
twice: once with search, once with the whole Book in the prompt.
*Teaches:* how much is lost to search, and how much the model gets wrong even with
all the text. This one uses paid model calls or a slow local model, so keep it
small.

Read a small difference with care. With 20 questions, one question is five
percentage points. Look at the individual questions that changed, not only at the
average.
