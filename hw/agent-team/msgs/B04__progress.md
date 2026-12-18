# B04 progress · 2026-12-18 16:05
- web/lib/rules.ts: reviewed against PROBLEM §5, DESIGN 4.1, BUGS-SECRET, REQUIREMENTS BR-G8..G10. The implementation is unchanged; only the G8 doc comment was updated (the brief now also says code points).
- vitest: 62/62 pass with BUG_MODE=0 and with BUG_MODE=1 (`cd web && npx -y vitest@2 run lib/rules.test.ts`).
