reviews: 411 questions, 23 lists, 109 settings.  Reading the list for the sent routes: 3.0 ms a question on average, included

| 0.95 of the exact ten on average | Mean ms | Runs | 95th | Processor ms | Found | Short answers | Times the first | 0% to 1% | 1% to 10% | 10% to 30% | 30% to 100% | Setting |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| qdrant copied | 3.7 | 1: 3.7 | 5.6 | 7.6 | 0.974 | 0 | 0.9 (0.7 to 1.2) | 2.1 | 4.2 | 4.7 | 4.6 | [128, 0] |
| runs and graph | 4.2 | 3: 3.8 to 5.0 | 9.8 | 3.9 | 0.962 | 0 |  | 1.2 | 2.9 | 8.3 | 8.5 | [100, 200, 300000] |
| milvus copied | 6.0 | 2: 5.6 to 6.4 | 11.2 | 13.5 | 0.962 | 0 | 1.4 (1.0 to 2.2) | 4.0 | 8.3 | 6.7 | 4.6 | [64, ""] |
| vespa copied | 6.5 | 1: 6.5 | 18.6 | 7.9 | 0.950 | 0 | 1.5 (1.0 to 2.6) | 3.8 | 10.7 | 6.1 | 4.1 | [118, 0.01, 0.05, 0.2] |
| opensearch joined | 7.2 | 1: 7.2 | 19.2 | 7.2 | 0.972 | 0 | 1.7 (1.1 to 2.8) | 2.9 | 12.4 | 6.1 | 6.1 | [512, 80000, 0] |
| vespa joined | 7.6 | 1: 7.6 | 20.6 | 10.0 | 0.958 | 0 | 1.8 (1.1 to 3.0) | 3.8 | 13.2 | 6.4 | 4.9 | [118, 0.01, 0.05, 0.2] |
| runs | 8.4 | 3: 8.1 to 8.7 | 33.2 | 8.2 | 0.964 | 0 | 2.0 (1.1 to 3.0) | 1.0 | 2.7 | 6.8 | 32.0 | [3, 50] |
| weaviate copied | 8.8 | 1: 8.8 | 21.8 | 9.5 | 0.964 | 0 | 2.1 (1.2 to 3.9) | 3.6 | 15.6 | 8.4 | 5.8 | [256, "pathseer", 40000] |
| parent runs and graph | 10.2 | 3: 9.6 to 11.2 | 17.6 | 9.8 | 0.952 | 0 | 2.4 (1.8 to 3.4) | 2.5 | 12.0 | 17.3 | 14.4 | [100, 400, 75000] |
| opensearch copied | 10.7 | 1: 10.7 | 22.4 | 11.8 | 0.972 | 0 | 2.5 (1.8 to 3.7) | 4.7 | 15.0 | 9.2 | 14.0 | [512, 80000, 0] |
| opensearch sent | 15.3 | 2: 14.3 to 16.3 | 42.0 | 11.4 | 0.973 | 0 | 3.6 (2.3 to 5.4) | 3.4 | 18.6 | 31.0 | 17.3 | [256, 160000, 0] |
| qdrant sent | 16.7 | 1: 16.7 | 70.2 | 24.9 | 0.974 | 0 | 3.9 (2.5 to 5.5) | 3.0 | 7.6 | 15.2 | 55.8 | [128, 0] |
| paradedb join | 17.5 | 1: 17.5 | 28.5 | 16.7 | 0.968 | 0 | 4.1 (3.0 to 5.8) | 6.1 | 22.9 | 23.6 | 21.9 | [300, 20000] |
| vespa sent | 20.2 | 1: 20.2 | 52.8 | 23.1 | 0.970 | 0 | 4.8 (3.6 to 6.1) | 4.9 | 20.3 | 22.9 | 43.2 | [118, 0.01, 0.05, 0] |
| milvus sent | 24.9 | 2: 24.8 to 25.1 | 86.1 | 42.1 | 0.962 | 0 | 5.9 (3.9 to 8.0) | 5.0 | 13.3 | 23.7 | 78.9 | [64, ""] |
| parent runs | 28.8 | 3: 27.6 to 31.0 | 100.7 | 28.4 | 0.993 | 0 | 6.8 (4.5 to 8.8) | 2.2 | 11.1 | 41.0 | 94.3 | [100] |
| weaviate sent | not reached |  |  |  | 0.947 at best | 0 |  |  |  |  |  | [256, "acorn", 40000] |

| 0.95 of the exact ten on every list | Mean ms | Runs | 95th | Processor ms | Found | Short answers | Times the first | 0% to 1% | 1% to 10% | 10% to 30% | 30% to 100% | Setting |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| qdrant copied | 8.1 | 1: 8.1 | 14.1 | 20.6 | 0.998 | 0 |  | 3.1 | 9.3 | 11.2 | 11.7 | [512, 0] |
| milvus copied | 8.4 | 2: 8.0 to 8.7 | 16.4 | 20.6 | 0.993 | 0 |  | 4.0 | 10.0 | 15.3 | 7.5 | [256, ""] |
| runs | 8.6 | 3: 8.5 to 8.8 | 33.4 | 8.4 | 0.993 | 0 |  | 1.2 | 2.9 | 7.0 | 32.0 | [3, 100] |
| weaviate copied | 14.3 | 1: 14.3 | 39.4 | 13.8 | 0.984 | 0 |  | 3.8 | 26.5 | 15.3 | 9.7 | [512, "pathseer", 40000] |
| opensearch joined | 16.3 | 1: 16.3 | 40.7 | 15.7 | 0.996 | 0 |  | 3.1 | 17.0 | 51.2 | 10.3 | [1024, 330000, 0] |
| opensearch copied | 18.0 | 1: 18.0 | 42.9 | 19.0 | 0.996 | 0 |  | 3.2 | 17.6 | 53.5 | 16.3 | [1024, 330000, 0] |
| qdrant sent | 21.9 | 1: 21.9 | 80.2 | 40.5 | 0.998 | 0 |  | 4.3 | 13.3 | 22.3 | 65.6 | [512, 0] |
| paradedb join | 26.5 | 1: 26.5 | 50.2 | 26.2 | 0.996 | 0 |  | 5.3 | 33.9 | 36.8 | 40.6 | [1000, 20000] |
| milvus sent | 27.3 | 2: 26.9 to 27.7 | 93.5 | 49.4 | 0.993 | 0 |  | 5.1 | 15.5 | 30.0 | 82.3 | [256, ""] |
| parent runs | 28.8 | 3: 27.6 to 31.0 | 100.7 | 28.4 | 0.993 | 0 |  | 2.2 | 11.1 | 41.0 | 94.3 | [100] |
| opensearch sent | not reached |  |  |  | 0.991 at best | 0 |  |  |  |  |  | [512, 330000, 0] |
| parent runs and graph | not reached |  |  |  | 0.987 at best | 0 |  |  |  |  |  | [100, 1000, 300000] |
| runs and graph | not reached |  |  |  | 0.991 at best | 0 |  |  |  |  |  | [100, 1000, 800000] |
| vespa copied | not reached |  |  |  | 0.981 at best | 0 |  |  |  |  |  | [246, 0.01, 0.02, 0] |
| vespa joined | not reached |  |  |  | 0.981 at best | 0 |  |  |  |  |  | [246, 0.01, 0.02, 0] |
| vespa sent | not reached |  |  |  | 0.981 at best | 0 |  |  |  |  |  | [246, 0.01, 0.02, 0] |
| weaviate sent | not reached |  |  |  | 0.947 at best | 0 |  |  |  |  |  | [256, "acorn", 40000] |

| Times as slow as runs and graph, same settings as in the first table | Lists under 10% of the rows | Lists of 10% and more |
|---|---|---|
| runs and graph | 1, finds 0.997 | 1, finds 0.894 |
| qdrant copied | 1.5 (1.3 to 1.8), finds 0.993 | 0.6 (0.4 to 0.7), finds 0.939 |
| milvus copied | 3.0 (2.4 to 3.5), finds 0.992 | 0.7 (0.5 to 1.0), finds 0.906 |
| vespa copied | 3.5 (2.3 to 4.9), finds 0.978 | 0.6 (0.5 to 0.8), finds 0.896 |
| opensearch joined | 3.7 (2.4 to 4.9), finds 0.994 | 0.7 (0.6 to 1.0), finds 0.927 |
| vespa joined | 4.2 (2.8 to 5.4), finds 0.990 | 0.7 (0.6 to 0.8), finds 0.896 |
| runs | 0.9 (0.8 to 0.9), finds 0.975 | 2.5 (1.2 to 4.1), finds 0.944 |
| weaviate copied | 4.7 (2.9 to 7.9), finds 0.979 | 0.8 (0.6 to 1.3), finds 0.936 |
| parent runs and graph | 3.6 (2.5 to 5.1), finds 0.979 | 1.9 (1.4 to 2.7), finds 0.898 |
| opensearch copied | 4.8 (3.4 to 6.0), finds 0.994 | 1.4 (1.0 to 1.8), finds 0.927 |
| opensearch sent | 5.4 (4.0 to 6.3), finds 1.000 | 2.8 (1.3 to 5.3), finds 0.921 |
| qdrant sent | 2.6 (2.4 to 2.9), finds 0.993 | 4.6 (2.4 to 7.0), finds 0.939 |
| paradedb join | 7.1 (5.7 to 8.6), finds 0.983 | 2.7 (1.9 to 3.8), finds 0.938 |
| vespa sent | 6.2 (4.5 to 7.7), finds 0.996 | 4.1 (2.7 to 5.6), finds 0.920 |
| milvus sent | 4.5 (4.0 to 4.9), finds 0.992 | 6.6 (3.6 to 9.9), finds 0.906 |
| parent runs | 3.3 (2.3 to 4.1), finds 0.997 | 8.5 (5.7 to 11.2), finds 0.985 |

Repeats: 39 settings were run more than once; their mean times differ by 13% in the middle and 33% at most (opensearch joined [64, -1, 0]: [4.0, 3.0] ms).
