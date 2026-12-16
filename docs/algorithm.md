# How Callrift compares calls

The comparison is directional. For each baseline callable, Callrift asks whether **every call accepted by its signature** can also bind to the candidate signature.

## Finding an example

A call shape consists of a positional count `n` and a set of distinct keyword names `K`. Values do not affect ordinary Python parameter binding.

For a fixed `n`, a signature either rejects the positional count or describes two sets.

- `R` contains the required keywords. These are mandatory keyword-only parameters plus required positional-or-keyword parameters left unfilled.
- `A` contains the permitted keywords. A positional-or-keyword parameter already filled positionally is forbidden even with `**kwargs`. A positional-only name may appear in `**kwargs`.

The signature accepts the call exactly when **R ⊆ K ⊆ A**.

1. Skip positional counts the baseline rejects.
2. Try the baseline’s smallest set `R` against the candidate. If the candidate rejects it, this is a minimum-size example at that count.
3. Otherwise, look for a single keyword allowed by the baseline and forbidden by the candidate. Add it to `R`. If no such keyword exists, every valid baseline set for this count also works in the candidate.

Only the names in the two declarations and one fresh keyword need probing. All other keyword names have the same treatment. For `*args`, the behavior stabilizes one past the larger number of fixed positional parameters. There is no need to enumerate keyword subsets.

Callrift chooses the fewest arguments across all counts and prefers positional arguments on ties. Under the ordinary signature model this takes quadratic time in the number of parameters. The [interpreter test](../tests/test_binding.py) compares the solver with real calls on 400 ordered pairs of local Python functions, including positional-only defaults and variadic arguments.

## A subtle example

```python
# Baseline
def send(target, /, **options): ...


# Candidate
def send(target, **options): ...
```

`send(..., target=...)` is legal in the baseline. Its first argument fills `target` and the keyword enters `options`. In the candidate, the keyword attempts to fill `target` a second time. The solver detects this even though the parameter names are unchanged.

## Reading a report

`callrift --format json` emits a UTF-8 object. `schema_version` is currently `1`. Consumers should tolerate extra fields.

| Field | Meaning |
| --- | --- |
| `baseline`, `candidate`, `consumer` | Input basenames. Consumer is null if omitted |
| `scope` | Case-sensitive glob over dotted public names |
| `analyzed` | Number of resolved baseline names in scope, including aliases |
| `breaking`, `review` | Number of findings at each level |
| `checked_calls` | Resolved consumer calls that bind to the baseline |
| `skipped_calls` | Resolved calls with unpacking or an invalid baseline binding |
| `affected` | Count of recorded consumer sites, including those requiring review |
| `findings` | At most one primary finding per baseline name, with affected names first |
| `notes` | Static resolution limitations encountered during inspection |

Each finding has `symbol`, `level`, `code`, `reason`, `example`, `before`, `after`, `defined_before`, `defined_after` and `sites`. The candidate signature and location may be null. Sites contain `location`, `call`, `reason` and `level`. A single swap can reject mixed calls while silently reordering fully positional calls. Each site carries its own severity. Paths are relative to the analyzed input and line numbers start at one. A method name denotes the bound call on an instance unless it is a class or static method. Ellipses stand for omitted values.

| Code | Interpretation |
| --- | --- |
| `removed` | No public candidate definition found |
| `async` | The declaration changed between synchronous and asynchronous |
| `rejected` | The candidate signature rejects the example |
| `rebound` | Accepted arguments may move between positions, named parameters and variadic collections |
| `descriptor` | The kind of callable changed |
| `unresolved` | The candidate still exposes a name but the signature needs manual inspection |

## Limits

- Use a Python interpreter that understands the syntax in both inputs. Only `.py` files are analyzed. Directories skip hidden entries, symlinks, virtual environments named `venv` and common build folders. Explicit file pairs use the baseline module name.
- Public definitions come from literal `__all__` when available, otherwise names without a leading underscore. The resolver follows package-level imports, explicit aliases and local wildcard re-exports. Dynamic exports, conditional definitions, name reassignment and cyclic imports can affect resolution. Removing an export from `__all__` can be a public API change even when direct attribute access still works.
- Calls to an imported alias, a direct constructor, `Class().method(...)` and single-base `super()` can be resolved. The scanner does not infer variable types, perform full control-flow analysis or follow values through arbitrary assignments. Unresolved names never enter the call counts. A call site is a syntactic match, not evidence of execution.
- Method analysis uses directly declared methods. Multiple inheritance, generated constructors, overload sets, monkey patches and arbitrary decorators need manual review. A primary signature error can coexist with other behavioral changes.
- Annotations, return types, exception behavior, default values and changes within a function body are outside the model. Pair the results with a test suite.
- Each input is limited to 5,000 Python files, 2 MiB per file and 32 MiB of Python source in total. A size limit, duplicate module, parse failure or empty baseline selection stops the comparison. See [security guidance](../SECURITY.md) for untrusted inputs.
