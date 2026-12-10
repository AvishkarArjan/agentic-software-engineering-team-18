# Measurement log sources

The archived logs and aggregate files are already tracked under the team's Task 1 and Task 2 folders. Use the source commit and run identifiers in the parent README and `build_results.py` to identify them. The generated tables reference these files without duplicating them.

`bench-main/` contains the live experiment `d3db2312e1d5`. Each arm and run contains one directory per task, with `llm.jsonl` and `result.json` for every executed attempt. The experiment root contains `suite_results.json`. Debug-only fake runs are kept outside the upload folder.
