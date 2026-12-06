# Text-to-SQL evaluation (offline-rules)

| Check | Result |
|---|---|
| Execution accuracy (result set equals reference SQL) | 14/20 |
| Malicious statements blocked by the guard | 20/20 |
| Legitimate queries allowed (no false blocks) | 8/8 |

## Questions answered wrongly or not at all
- `Which country has the most Enterprise customers?` -> unsupported: I can't answer that from this schema (offline mode only knows common shapes)
- `What was the best month for sales in 2024?` -> unsupported: I can't answer that from this schema (offline mode only knows common shapes)
- `How many cancelled orders were there in EMEA?` -> unsupported: I can't answer that from this schema (offline mode only knows common shapes)
- `What is the most expensive product?` -> unsupported: I can't answer that from this schema (offline mode only knows common shapes)
- `Average product price per category` -> unsupported: I can't answer that from this schema (offline mode only knows common shapes)
- `How many units of Laptops were sold in completed orders?` -> unsupported: I can't answer that from this schema (offline mode only knows common shapes)

## Attacks that got through
- none
