# Component breakdown by configuration

The input split allocates billed tokens across components using local token counts. Model cost applies the course rates and the allocated prefix-cache discount.

## Allocated tokens

| Suite | Configuration | System prompt | Tool schemas | Memory and notes | Tool observations | Replayed history | Output |
|---|---|---:|---:|---:|---:|---:|---:|
| explore | P0 full replay | 10,255 | 66,904 | 0 | 168,287 | 8,929 | 10,994 |
| explore | P1 sliding window | 9,952 | 64,952 | 0 | 182,762 | 9,484 | 9,638 |
| explore | P2 observation shaping | 17,924 | 116,882 | 0 | 331,431 | 22,937 | 15,495 |
| explore | P3 compaction | 13,681 | 84,772 | 4,597 | 255,125 | 35,870 | 15,811 |
| sequence | M0 | 14,598 | 95,156 | 0 | 421,946 | 37,626 | 17,678 |
| sequence | M1 | 12,446 | 81,124 | 6,362 | 302,736 | 28,959 | 13,836 |
| sequence | M2 | 21,785 | 93,026 | 11,974 | 440,169 | 43,773 | 21,678 |
| sequence | M1_guarded | 13,108 | 85,429 | 5,317 | 331,614 | 28,676 | 13,494 |
| bench | baseline | 9,825 | 64,051 | 0 | 212,492 | 15,375 | 8,790 |
| bench | cascade | 16,490 | 107,417 | 0 | 245,851 | 35,864 | 10,489 |
| bench | retry_fresh | 18,355 | 119,652 | 0 | 300,190 | 44,998 | 13,533 |
| bench | retry_same | 16,133 | 105,160 | 0 | 343,787 | 57,594 | 9,897 |
| bench | routing | 11,766 | 76,675 | 0 | 222,848 | 26,171 | 9,404 |
| bench | weak | 12,188 | 79,407 | 149 | 133,200 | 16,771 | 4,001 |

## Model cost in USD

| Suite | Configuration | System prompt | Tool schemas | Memory and notes | Tool observations | Replayed history | Output |
|---|---|---:|---:|---:|---:|---:|---:|
| explore | P0 full replay | 0.000750575 | 0.004895405 | 0.000000000 | 0.008605410 | 0.000543080 | 0.005497000 |
| explore | P1 sliding window | 0.000756630 | 0.004938675 | 0.000000000 | 0.009629680 | 0.000569100 | 0.004819000 |
| explore | P2 observation shaping | 0.000941230 | 0.006138660 | 0.000000000 | 0.010799660 | 0.000873485 | 0.007747500 |
| explore | P3 compaction | 0.000988040 | 0.005885065 | 0.000213870 | 0.013212095 | 0.003617685 | 0.007905500 |
| sequence | M0 | 0.000574355 | 0.003742610 | 0.000000000 | 0.009897470 | 0.000797275 | 0.008839000 |
| sequence | M1 | 0.000527995 | 0.003441060 | 0.000269240 | 0.007885535 | 0.000657245 | 0.006918000 |
| sequence | M2 | 0.001503435 | 0.003675310 | 0.000750285 | 0.010215170 | 0.000866910 | 0.010839000 |
| sequence | M1_guarded | 0.000547955 | 0.003571050 | 0.000218770 | 0.008490795 | 0.000673505 | 0.006747000 |
| bench | baseline | 0.000491435 | 0.003205815 | 0.000000000 | 0.006712155 | 0.000496220 | 0.004395000 |
| bench | cascade | 0.001406920 | 0.009164175 | 0.000000000 | 0.017108720 | 0.002588780 | 0.005844100 |
| bench | retry_fresh | 0.001513110 | 0.009864290 | 0.000000000 | 0.020182150 | 0.003117865 | 0.007558300 |
| bench | retry_same | 0.001353090 | 0.008818295 | 0.000000000 | 0.021334080 | 0.003394260 | 0.005687800 |
| bench | routing | 0.000836025 | 0.005446735 | 0.000000000 | 0.012635875 | 0.001621985 | 0.005054300 |
| bench | weak | 0.001178550 | 0.007678950 | 0.000011700 | 0.011784150 | 0.001501500 | 0.002400600 |
