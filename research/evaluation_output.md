## Hand-labelled held-out sample (n=200, claims=103)

| Classifier | Precision | Recall | F1 | TP | FP | FN |
|---|---:|---:|---:|---:|---:|---:|
| keyword v0.1 (old) | 0.94 | 0.33 | 0.49 | 34 | 2 | 69 |
| patterns v0.2 (new) | 0.97 | 0.87 | 0.92 | 90 | 3 | 13 |
| patterns v0.2, strong only | 0.97 | 0.60 | 0.74 | 62 | 2 | 41 |

New classifier, gold -> predicted: {('claim', 'claim'): 90, ('claim', 'none'): 13, ('grant', 'grant'): 1, ('grant', 'none'): 3, ('none', 'claim'): 2, ('none', 'none'): 86, ('none', 'question'): 1, ('question', 'question'): 2, ('release', 'claim'): 1, ('release', 'none'): 1}

Random strata only (n=120, claims=37):
  keyword v0.1 (old): P=0.92 R=0.32 F1=0.48
  patterns v0.2 (new): P=0.97 R=0.84 F1=0.90
  patterns v0.2, strong only: P=0.96 R=0.59 F1=0.73

## Weak labels: recall on 'first comment before opening a linked PR'

| Split | n | keyword v0.1 | patterns v0.2 |
|---|---:|---:|---:|
| dev repos (patterns written here) | 855 | 0.53 | 0.85 |
| held-out repos | 660 | 0.30 | 0.77 |
