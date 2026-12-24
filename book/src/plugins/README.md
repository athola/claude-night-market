# Plugin Overview

Night Market Flow organizes plugins into four layers,
each building on the foundations below.

## Architecture

```mermaid
graph TB
    subgraph Meta[Meta Layer]
        abstract[abstract<br/>Plugin infrastructure]
    end

    subgraph Foundation[Foundation Layer]
        imbue[imbue<br/>Intelligent workflows]
        sanctum[sanctum<br/>Git & workspace ops]
        leyline[leyline<br/>Pipeline building blocks]
    end

    subgraph Utility[Utility Layer]
        conserve[conserve<br/>Resource optimization]
        conjure[conjure<br/>External delegation]
        hookify[hookify<br/>Behavior rules]
        egregore[egregore<br/>Unattended runs]
        herald[herald<br/>Notifications]
        oracle[oracle<br/>Local ML inference]
    end

    subgraph Domain[Domain Specialists]
        archetypes[archetypes<br/>Architecture patterns]
        pensive[pensive<br/>Code review toolkit]
        parseltongue[parseltongue<br/>Python development]
        memory_palace[memory-palace<br/>Spatial memory]
        spec_kit[spec-kit<br/>Spec-driven dev]
        minister[minister<br/>Release management]
        attune[attune<br/>Full-cycle development]
        scribe[scribe<br/>Documentation review]
        cartograph[cartograph<br/>Codebase visualization]
        gauntlet[gauntlet<br/>Codebase learning]
        phantom[phantom<br/>Computer use]
        scry[scry<br/>Recordings]
        tome[tome<br/>Research]
    end

    abstract --> leyline
    pensive --> imbue
    pensive --> sanctum
    sanctum --> imbue
    conjure --> leyline
    spec_kit --> imbue
    scribe --> imbue
    scribe --> conserve
    egregore --> leyline
    egregore --> herald
    gauntlet --> leyline
    gauntlet --> oracle
    tome --> leyline

    style Meta fill:#fff3e0,stroke:#e65100
    style Foundation fill:#e1f5fe,stroke:#01579b
    style Utility fill:#f3e5f5,stroke:#4a148c
    style Domain fill:#e8f5e8,stroke:#1b5e20
```

## Layer Summary

| Layer | Purpose | Plugins |
|-------|---------|---------|
| **Meta** | Plugin infrastructure and evaluation | abstract |
| **Foundation** | Core workflow methodologies | imbue, sanctum, leyline |
| **Utility** | Resource optimization and delegation | conserve, conjure, hookify, egregore, herald, oracle |
| **Domain** | Specialized task execution | archetypes, pensive, parseltongue, memory-palace, spec-kit, minister, attune, scribe, cartograph, gauntlet, phantom, scry, tome |

## Dependency Rules

1. **Downward Only**: Plugins depend on lower layers, never upward
2. **Foundation First**: Most domain plugins work better with foundation
   plugins installed
3. **Graceful Degradation**: Plugins function standalone
   but gain capabilities with dependencies

## Quick Installation

### Minimal (Git Workflows)
```bash
/plugin install sanctum@night-market-flow
```

### Standard (Development)
```bash
/plugin install sanctum@night-market-flow
/plugin install imbue@night-market-flow
/plugin install spec-kit@night-market-flow
```

### Full (All Capabilities)
```bash
/plugin install abstract@night-market-flow
/plugin install imbue@night-market-flow
/plugin install sanctum@night-market-flow
/plugin install leyline@night-market-flow
/plugin install conserve@night-market-flow
/plugin install conjure@night-market-flow
/plugin install archetypes@night-market-flow
/plugin install pensive@night-market-flow
/plugin install parseltongue@night-market-flow
/plugin install memory-palace@night-market-flow
/plugin install spec-kit@night-market-flow
/plugin install minister@night-market-flow
/plugin install attune@night-market-flow
/plugin install scribe@night-market-flow
```

## Browse by Layer

- [Meta Layer](meta-layer.md) - Plugin infrastructure
- [Foundation Layer](foundation-layer.md) - Core workflows
- [Utility Layer](utility-layer.md) - Resource optimization
- [Domain Specialists](domain-specialists.md) - Specialized tasks

## Browse by Plugin

| Plugin | Description |
|--------|-------------|
| [abstract](abstract.md) | Meta-skills for plugin development |
| [imbue](imbue.md) | Analysis and evidence gathering |
| [sanctum](sanctum.md) | Git and workspace operations |
| [leyline](leyline.md) | Infrastructure building blocks |
| [conserve](conserve.md) | Context and resource optimization |
| [conjure](conjure.md) | External LLM delegation |
| [archetypes](archetypes.md) | Architecture paradigms |
| [pensive](pensive.md) | Code review toolkit |
| [parseltongue](parseltongue.md) | Python development |
| [memory-palace](memory-palace.md) | Knowledge organization |
| [spec-kit](spec-kit.md) | Specification-driven development |
| [minister](minister.md) | Release management |
| [attune](attune.md) | Full-cycle project development |
| [scribe](scribe.md) | Documentation review and AI slop detection |

<div class="achievement-hint" data-achievement="plugin-explorer">
Read all plugin pages to unlock: Plugin Explorer
</div>
