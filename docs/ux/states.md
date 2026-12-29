# State precedence and acceptance fixtures

Read top to bottom. The operation state takes priority over freshness. Never infer a failure from the age alone. The timeline stays visible even during pauses. The snapshot counts stale and open independently, including any overlap. Server-rendered loads use browser navigation. No timer generates fake progress.

| Input or trigger | Visible result and action | Accessibility and evidence |
| --- | --- | --- |
| Database read failed | 503, unknown health, retry | Alert, test_public |
| Empty projection | No public services, replay if enabled or home | Heading and link, test_navigation |
| No monitors in console | Create privately or ask for targets | Form link and text, test_admin |
| Archived | Removed publicly, console retains history | Read-only heading, test_journeys |
| Paused, possibly open | Pause notice takes priority over stale, resume privately | Text plus timeline, test_public |
| New epoch | Wait for first sample and refresh | Explicit text, test_states |
| Observed age exceeds two intervals plus timeout | Stale with timestamp, health unknown now | Dated observation, test_public |
| Fresh, incomplete | Last measured health and coverage warning | Counts and table, test_public |
| Suspect or down | Waiting for confirmation or open incident | Health label and timestamps, test_states |
| Recovering or recovered | Await second success or show resolution | Text plus live replay step, test_demo |
| Zero denominator | No data, distinct from 0% | Definition list, test_states |
| Form pending or rejected | Saving only during POST, prevent double submit, return focus to error or notice | aria-busy, role alert/status and autofocus, test_admin |
| Optional feature off | Navigation omits link. Direct access returns 404 | test_navigation |
