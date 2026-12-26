# Model bake-off test set (60 complaints)

`complaints_60.jsonl`: 20 Marathi, 20 Hindi, 20 English, including mixed language, missing place,
3 duplicate pairs (`dup:A/B`), hidden sensitive cases and one prompt-injection attempt.

> ⚠️ The Marathi and Hindi texts were drafted with AI help. **A native speaker in the team must check
> and correct them** before the final bake-off. Expected answers use the official Category Master IDs.

Pass rule (plan): ≥ 90% correct category, 100% valid JSON, ≤ 3 s per draft on the GPU,
0 sensitive cases auto-routed.
