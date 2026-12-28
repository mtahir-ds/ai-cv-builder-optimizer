# Evidence

Test names refer to `tests/`; the full run is in [test-run.txt](test-run.txt).

## Guardrails

| Guardrail | Proof |
|---|---|
| Text that is not a job description | [screenshot](guardrail-not-a-job-description.png), `test_not_a_job_description_is_400` |
| Empty or overly long JD and answers | `test_job_description_length_limits`, `test_a_rejected_answer_keeps_the_question_open` |
| Jailbreak in the chat | [screenshot](guardrail-jailbreak-in-chat.png), `test_answer_that_is_only_an_attack_is_rejected` |
| Injection inside a CV | [screenshot](ui-04-pathb-results.png) (activity item 1), `test_visible_injection_is_removed_and_reported` |
| Hidden text in PDF and DOCX | `test_hidden_pdf_text_is_dropped`, `test_docx_reads_header_and_table_but_not_hidden_text` |
| Fabrication | `tests/test_fact_checker.py`, [notebook 03](../../notebooks/03_writer_fact_checker.ipynb) |
| No personal data in errors | `test_gives_up_on_bad_output_without_leaking_it`, `test_secrets_are_masked` |
| Delete session data | [Swagger 204](swagger-4-delete-204.png), `test_path_a_from_start_to_download_and_delete` |
| Rate limit (429) | `test_rate_limit_is_429` |

## Edge cases

| Edge case | How it is handled | Proof |
|---|---|---|
| Scanned CV with no text | 400 with a clear message | `test_pdf_without_text_is_rejected` |
| Two-column PDF | Columns read one after the other | `test_reads_two_columns_one_after_the_other` |
| CV using tables or headers | All paragraphs are read | `test_docx_reads_header_and_table_but_not_hidden_text` |
| Missing most must-haves | Honest "weak match" message | `test_weak_match_is_said_plainly`, eval cases a03, a04, b07 |
| Unhelpful answers | Question and topic limits | `test_interview_stops_at_the_question_limit`, `test_a_topic_is_asked_at_most_twice` |
| "I don't have that" | Nothing recorded | `test_denied_skills_are_not_recorded` |
| Contradicting dates | First value kept, user told | `test_a_contradicting_date_is_reported_not_silently_changed` |
| Fresh graduate | Projects and education carry the CV | eval cases a05, b08 |
| LLM outage mid-interview | 503, then `/retry` resumes | `test_outage_mid_interview_keeps_the_answer` |
| Concurrent sessions | State is separate per session | `test_sessions_do_not_share_state` |

## API (Swagger UI)

[All endpoints](swagger-endpoints.png), [201 create](swagger-1-create-session-201.png),
[409 too early](swagger-2-generate-too-early-409.png), [200 answer](swagger-3-finish-interview-200.png),
[204 delete](swagger-4-delete-204.png)

## Monitoring

[Dashboard](monitoring-dashboard.png): latency p50 and p95, tokens, cost and error rate per agent and path.

**To add before submission:** a screenshot of a session trace in Langfuse (`langfuse-trace.png`), and both paths
running at the deployed URL.

## User interface

[Start](ui-01-start.png), [gap analysis](ui-02-pathb-gaps-and-interview.png), [profile review](ui-03-profile-review.png),
[results](ui-04-pathb-results.png)
