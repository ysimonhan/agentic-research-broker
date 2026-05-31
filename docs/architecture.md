# Architecture

The broker separates long-running research into explicit workflow states:

```text
submitted -> running -> completed
                    \-> failed
```

The key boundary is between request submission and provider execution. API callers receive a `job_id` quickly, while a background worker handles the slow provider call and stores the normalized result.

