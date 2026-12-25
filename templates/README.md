# Batch starters

From the repository root, preview three requests offline.

```sh
grok-kit batch templates/batch/code-review.jsonl --dry-run
```

With `XAI_API_KEY` set, run the same file and write the results.

```sh
grok-kit batch templates/batch/code-review.jsonl --out reviews.jsonl
```

Copy a file from [batch](batch) and edit one JSON object per line. Give each
request a unique `id` and replace `prompt` with your own code or question.
Use `\n` for line breaks inside a string. Choose an optional `preset` from
`grok-kit presets` and set `web` to `true` for live search.

- [Code review](batch/code-review.jsonl) covers shared state, retries and edge cases.
- [Research](batch/research.jsonl) asks for evidence from live web searches.
- [Content planning](batch/content-plan.jsonl) drafts Korean article outlines.
