# Release checklist

The release unit is a Git tag and its matching Python wheel and source archive. Publication on package indexes is separate.

1. Review open regressions, API changes and known limitations. Update `CHANGELOG.md`, `pyproject.toml` and `src/callrift/__init__.py` together. Keep docs and Action references aligned with the version.
2. Follow [the local checks](../CONTRIBUTING.md). Run `python scripts/reproduce.py`, read both historical reports and check that the reported consumer locations match the pinned source.
3. From a clean checkout, run the commands below in a fresh virtual environment.
4. Check the GitHub Actions run for the exact commit. Review the wheel contents, inspect the example report and test the installed CLI outside the checkout.
5. For subsequent releases compare the previous and current wheels with `callrift old.whl new.whl --scope 'callrift.*'`. Explain any breaking changes and supply a migration example.
6. Tag the reviewed commit, attach both distributions and a SHA-256 checksum file to the GitHub release, and include the changes and known limits in the release notes. Verify the downloaded artifacts. Publish a new patch for a fix and preserve existing tags.

```sh
python -m pip install build twine
python -m build
python -m twine check --strict dist/*
python -m pip install --no-deps dist/*.whl
callrift --version
callrift examples/before examples/after --consumer examples/consumer --fail-on never -f html -o demo.html
callrift dist/*.whl dist/*.whl
(cd dist && sha256sum *.whl *.tar.gz > SHA256SUMS)
```

## Promote the tested packages

The [manual release workflow](../.github/workflows/release.yml) uploads the packages produced by Checks. It reads release notes from `.github/releases/vX.Y.Z.md` on the same commit. Prepare those notes before merging the version update. Once the push run on `main` succeeds, tag that same commit, push the tag and choose **Actions → Release tested packages → Run workflow** on `main`. Supply the numeric Checks run ID and existing tag.

The workflow requires an exact commit match and a successful push run, and reads only the named distribution and case-study artifacts. It creates the GitHub release with those files and checksums. It never publishes to PyPI. Verify the downloaded files with `sha256sum --check SHA256SUMS`.
