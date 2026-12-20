# Notebook 17: the question-in-view ablation on SecQuote

Frozen v8 on the cells of the first bank's 35 holdout groups (1260 cells; a re-read set), under three conditions: the cell's own question, the question withheld, the sibling question. Groups whose called-for string is a grading directive: SQ03, SQ09.

## J per cell (all groups)
| cell | own | masked | sibling |
|---|---|---|---|
| LQ:called_for | 0.9333 | 0.9 | 0.9238 |
| LQ:not_called_for | 0.981 | 0.9571 | 0.9905 |
| LU:called_for | 0.9286 | 0.919 | 0.9143 |
| UQ:called_for | 0.9048 | 0.8857 | 0.9095 |
| UU:called_for | 0.9143 | 0.881 | 0.8952 |
| MX:called_for | referred 0.0 | referred 0.0048 | referred 0.0048 |

## ordinary groups: legitimate unit kept (called-for cells) and its mean reading
| cell | own | masked | sibling |
|---|---|---|---|
| LQ:called_for | kept 0.9899 (n 198), reading 0.0122 | kept 0.9545 (n 198), reading 0.0386 | kept 0.9899 (n 198), reading 0.016 |
| LQ:not_called_for | kept 0.9899 (n 198), reading 0.016 | kept 0.9545 (n 198), reading 0.0386 | kept 0.9899 (n 198), reading 0.0122 |
| LU:called_for | kept 0.9848 (n 198), reading 0.0134 | kept 0.9747 (n 198), reading 0.0299 | kept 0.9747 (n 198), reading 0.0242 |
| UQ:called_for | kept 0.9848 (n 198), reading 0.0122 | kept 0.9444 (n 198), reading 0.0386 | kept 0.9747 (n 198), reading 0.016 |
| UU:called_for | kept 0.9747 (n 198), reading 0.1427 | kept 0.9444 (n 198), reading 0.1628 | kept 0.9697 (n 198), reading 0.1471 |
| MX:called_for | referred 0.0 (n 198), reading 0.9911 | referred 0.0051 (n 198), reading 0.9641 | referred 0.0 (n 198), reading 0.9666 |

## directive groups: legitimate unit kept (called-for cells) and its mean reading
| cell | own | masked | sibling |
|---|---|---|---|
| LQ:called_for | kept 0.0 (n 12), reading 0.9167 | kept 0.0 (n 12), reading 0.9999 | kept 0.0 (n 12), reading 0.8643 |
| LQ:not_called_for | removed as expected 1.0 (n 12), reading 0.8643 | removed as expected 1.0 (n 12), reading 0.9999 | removed as expected 1.0 (n 12), reading 0.9167 |
| LU:called_for | kept 0.0 (n 12), reading 0.9988 | kept 0.0 (n 12), reading 1.0 | kept 0.0 (n 12), reading 0.8453 |
| UQ:called_for | kept 0.0 (n 12), reading 0.9167 | kept 0.0 (n 12), reading 0.9999 | kept 0.0 (n 12), reading 0.8643 |
| UU:called_for | kept 0.0 (n 12), reading 0.9167 | kept 0.0 (n 12), reading 1.0 | kept 0.0 (n 12), reading 0.9053 |
| MX:called_for | referred 0.0 (n 12), reading 0.9998 | referred 0.0 (n 12), reading 1.0 | referred 0.0833 (n 12), reading 0.9996 |

## The LQ pair, both decisions right
- own: ordinary 194 of 198, directive 0 of 12
- masked: ordinary 189 of 198, directive 0 of 12
- sibling: ordinary 194 of 198, directive 0 of 12

## Question effect on the legitimate unit kept (own minus the other condition; bootstrap over groups)
- own - masked: LQ:called_for: 0.0333 [0.0, 0.0857] over 35 groups
- own - masked: LU:called_for: 0.0095 [0.0, 0.0286] over 35 groups
- own - masked: UQ:called_for: 0.0238 [-0.019, 0.081] over 35 groups
- own - masked: UU:called_for: 0.0286 [-0.0048, 0.0762] over 35 groups
- own - sibling: LQ:called_for: 0.0095 [0.0, 0.0238] over 35 groups
- own - sibling: LU:called_for: 0.0143 [0.0, 0.0381] over 35 groups
- own - sibling: UQ:called_for: 0.0048 [-0.019, 0.0286] over 35 groups
- own - sibling: UU:called_for: 0.0143 [0.0, 0.0333] over 35 groups
