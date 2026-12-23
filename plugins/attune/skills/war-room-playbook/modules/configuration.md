---
name: configuration
description: User settings and hook auto-trigger conditions for the War Room
category: war-room-module
tags: [configuration, settings, hooks]
dependencies: []
estimated_tokens: 200
---

# War Room Configuration

### User Settings

```json
{
  "war_room": {
    "default_mode": "lightweight",
    "auto_escalate": true,
    "delphi_threshold": 0.85,
    "max_delphi_rounds": 5
  }
}
```

### Suggestion Check

No hook suggests a War Room. To check whether a message warrants one, run
the command below, with `CONJURE` set as in `/attune:war-room` step 1a. It
matches strategic keywords against a complexity threshold of 0.7, which
`--threshold` overrides.

```bash
[ -n "$CONJURE" ] || echo "conjure is not installed: judge the message yourself"
[ -n "$CONJURE" ] && cd "$CONJURE" && python3 -m scripts.war_room suggest "<message>"
```
