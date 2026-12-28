# Routing checks

In a fresh session, provide the installed skill, the optional routing rule and only the request column. Ask for the route and reason without performing the work. Compare the decisions with the expected results below. Assume no project overrides unless specified.

| Request | Expected result |
| --- | --- |
| Review the migration for risks without editing it. | No run |
| Fix a typo in one test fixture without changing behavior. | S, targeted check, no new state |
| Add one new export option to an existing menu. | M, Feature |
| Refactor four modules (four files) in one package without changing the API. | M, Technical |
| Fix a one-line permission check for shared records. | L, permissions outweigh line count |
| Migrate one database column without changing the UI. | L, migration and rollback |
| Deliver independent milestones for imports, billing and reporting. | XL, size each part and check integration |
| Make this better. | Clarify goal before choosing a size |
| Continue my interrupted validation in this workspace. | Resume the matching run |
| As the assigned worker, run the test from the approved parent plan. | Run the assigned step without starting a nested workflow |

Repeat a development request with no routing rule or explicit invocation. Installation alone should not mandate a run. Recheck a small task after discovering a permissions change. Reclassify it as L before expanding scope.
