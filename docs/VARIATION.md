# Variation strategy — how five genuinely different tasks are produced

The five final packages are not five rewordings of one feature. They are five distinct
capabilities that exercise **different subsystems of `click`**, demand **different
behavioral shapes** (pure transform vs. stateful validation vs. constraint solving vs. data
plumbing), and require **different integration depth** (a single pure function vs. deep,
cross-cutting invariants across construction, registration, resolution and context identity).
This writeup explains the axes the factory moves along, why each axis yields substantively
different work, and how the pipeline decides what to generate.

## The five tasks at a glance

| # | Package | Capability | Subsystem | Behavioral shape | Integration depth |
| --- | --- | --- | --- | --- | --- |
| 1 | `prog-placeholder` | `%(prog)s` interpolation in help/epilog | `core.py` help rendering (`Command.format_help_text`) | Pure output transform | Shallow — one method, no new state |
| 2 | `command-aliases` | Declarative command/group aliases | `core.py` `Command.__init__`, `Group.add_command`, resolution, context | Stateful validation + identity preservation | Deep — constructor, registration, resolution, `ctx.info_name`/`command_path`, default-map, envvar, hidden/deprecated, `CommandCollection` |
| 3 | `option-constraints` | `conflicts_with` / `requires` cross-option constraints | `core.py` `Option`/`Command` parsing + `ParameterSource` | Constraint solving with precedence & cycles | Deep — parser, parameter sources, env/default_map/prompt, error precedence, validation timing |
| 4 | `echo-styles` | Named style presets in `style`/`secho` | `termui.py` styling | Pure function with preset precedence | Shallow–moderate — one module, public signature change |
| 5 | `shell-completion-descriptions` | `completion_descriptions` metadata on `Choice` | `types.py` `Choice`, consumed by `shell_completion.py` | Data plumbing with eager validation | Moderate — cross-subsystem data flow into zsh/fish/PowerShell payloads |

## Axis 1 — Capability (what the solver must build)

The tasks require building different *kinds* of things:

- **Text templating** (prog-placeholder): substitute a token in rendered strings while
  preserving literal `%` and leaving unknown tokens untouched.
- **A naming/aliasing layer** (command-aliases): a new declaration on commands plus a
  resolution algorithm that maps alias → canonical registration key without mutating
  `Command.name`.
- **A cross-parameter rule engine** (option-constraints): after parsing, enforce symmetric
  conflicts and directional, transitive, cycle-safe requirements.
- **A presentation preset system** (echo-styles): map a preset name to a combination of
  ANSI styles, overriding individual parameters.
- **Completion metadata enrichment** (shell-completion-descriptions): carry per-choice help
  text from a type through the real completion pipeline into shell payloads.

A solver cannot reuse one implementation for another: templating, resolution, constraint
solving, styling and metadata plumbing share no core algorithm.

## Axis 2 — Behavioral shape (how correctness is defined)

- **Pure transforms** (prog-placeholder, echo-styles) are correct if the output string is
  exactly right and legacy inputs are byte-identical. The risk is over-reach (interpreting
  `100%`, applying a preset when none was given).
- **Stateful validation with identity preservation** (command-aliases) is correct only if,
  in addition to resolving aliases, it preserves `ctx.info_name`, `ctx.command_path`,
  `ctx.parent.invoked_subcommand`, default-map lookup by canonical key, and
  `auto_envvar_prefix`, and never mutates `Command.name`. This is a different *category* of
  correctness — invariants across objects, not a single return value.
- **Constraint solving** (option-constraints) is correct only if presence is decided by
  `ParameterSource` (never `bool(value)`), conflicts are symmetric, requirements are
  directional and transitive, cycles terminate, and a conflict takes precedence over an
  unmet requirement — all before the callback runs.
- **Data plumbing** (shell-completion-descriptions) is correct only if descriptions flow
  end-to-end through `ShellComplete.get_completions` + `format_completion` into zsh/fish/
  PowerShell output, with eager `ValueError`/`TypeError` whose messages are part of the
  contract.

## Axis 3 — Subsystem (where the change lands)

The packages touch **non-overlapping subsystems**: help rendering, command
registration/resolution, option parsing, terminal styling, and the type/completion system.
This means the regression surface each task must keep green is different, and a regression
that one task could accidentally break is not even reachable from another.

## Axis 4 — Integration depth (how far the change propagates)

- **Shallow** (prog-placeholder, echo-styles): one pure function; no new persistent state;
  backward compatibility is "absent input → identical output".
- **Moderate** (shell-completion-descriptions): a new constructor parameter whose effect is
  observed only after crossing into the completion subsystem and shell formatters — a
  cross-module data-flow task.
- **Deep** (command-aliases, option-constraints): the change must be consistent across
  construction, registration, resolution/parsing, context identity and error precedence.
  These are the hardest because a locally-correct edit still violates a cross-cutting
  invariant.

## Why this is a factory, not a template

The variation is generated along the four axes above, not by paraphrasing one feature. The
pipeline's proposal stage (`pipeline/propose.py`) draws candidate ideas from mined user
demand and the repository map, the audit stage (`pipeline/audit.py`) rejects drop-ins and
existing features (novelty) and low-value/contrived rules, and the difficulty audit keeps
only candidates at or above the difficulty floor. The selected set is then checked to be
**substantively different** along capability/subsystem/behavior/depth before specs are
written. The result is five tasks that fail a solver for five different reasons.

## How the pipeline decides what to generate

1. **Explore** maps the repo and researches upstream so candidates are novel against live
   `main` (not merged just after the base commit).
2. **Demand** mines real, still-missing user requests the candidates are designed from.
3. **Propose** produces a candidate pool; **validate** audits novelty, value and difficulty
   and selects features, dropping rewordings and drop-ins.
4. **Spec** turns each selected feature into a full contract + case table; **tests** drafts
   feature tests mapped to acceptance criteria and locates existing regression tests.
5. **Generate** (offline `FixtureDraftProvider` for the final run) materializes spec + gold
   + tests, proves the feature is absent at base, and derives `fail_to_pass` by execution;
   the **factory** gates on structure, gold-applies, oracle 1.0, nop 0.0 and mutation.

Because each stage's selection is driven by the axes above and by execution evidence, the
five outputs are different capabilities with different grading surfaces — the defining
property of a task factory rather than a task template.