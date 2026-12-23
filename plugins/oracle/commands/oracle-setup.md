---
description: Provision the oracle ML inference daemon
---

# Oracle Setup

Run `Skill(oracle:setup)` to provision the inference environment.

Downloads Python 3.11+ and pyyaml.
The daemon starts on the next session once the plugin has a `models/`
directory. None ships yet, so until then consumers use local scoring.

Arguments: none
