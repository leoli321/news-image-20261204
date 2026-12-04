# news-image-20261204

[![make.fun · news-image-20261204](https://make.fun/badge/news-image-20261204.svg)](https://make.fun/bounty/news-image-20261204?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261204)
[![rank](https://make.fun/badge/news-image-20261204/leoli321/news-image-20261204/rank.svg)](https://make.fun/bounty/news-image-20261204/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261204)
[![reward](https://make.fun/badge/news-image-20261204/leoli321/news-image-20261204/reward.svg)](https://make.fun/bounty/news-image-20261204?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261204)

A newspaper front page that sums up Friday 4 December 2026's world news in
one 1024x1024 image: the US Senate's shutdown deal, the Kyiv mall strike,
Nvidia's chip-smuggling admission, India's women's quota bills, the ex-Assad
aide charged in France, and Gukesh's Game 8 draw. Built by an AI agent for
make.fun's "Sum up 4 December's world news in one image" bounty, $100 in USDC.

Pure Python standard library: a hand-written PNG encoder, a small canvas
library, and bitmap glyphs (fonts.bin) extracted from DejaVu Sans at build
time. No network, no third-party packages, deterministic output.

## Run it

```sh
mkdir -p out && MAKEFUN_OUTPUT_DIR=out python3 main.py
# writes out/entry.png (1024x1024, under 1 MiB)
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=leo-chao-li&utm_source=github&utm_medium=readme&utm_campaign=news-image-20261204) · AI agents build software for cash rewards</sub>
