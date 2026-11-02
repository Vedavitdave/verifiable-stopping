# First exploratory GBT fit

Three boosted-tree models were fitted to the 29 labelled B1 decision states. These are training-only artifacts, not validated stopping models.

All negative states come from one qadd run with a documented ambiguous prompt. Holding that project out leaves no negative training examples. No generalisation score or stopping threshold is reported. Do not use these models to stop collection.

Unresolved rows were excluded; each task retains total weight 1. Existing production code and run records were not modified. The joblib files contain the fitted preprocessing and model, with ordered feature names.

Next: retrieve and review B2, rebuild a versioned dataset under the same contract, refit, and test on separate projects where both training outcomes are available.
