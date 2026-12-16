# Pact Python FFI Changelog

All notable changes to this project will be documented in this file.

Note that this _only_ includes changes to the Python FFI interface. For changes to the Pact FFI itself, see the [Pact FFI changelog](https://github.com/pact-foundation/pact-reference/blob/master/rust/pact_ffi/CHANGELOG.md).

<!-- markdownlint-disable no-duplicate-heading -->
<!-- markdownlint-disable emphasis-style -->
<!-- markdownlint-disable strong-style -->

## [pact-python-ffi/0.5.14.1] _2026-12-16_

### ⚙️ Miscellaneous Tasks

-   _(release)_ Credit PR authors when a commit has no GitHub login
-   _(release)_ Pact-python-ffi v0.5.14.0

### � Other

-   _(docs)_ Switch from MkDocs to Zensical

### Contributors

-   @JP-Ellis

## [pact-python-ffi/0.5.14.0] _2026-12-16_

### ⚙️ Miscellaneous Tasks

-   _(release)_ Credit PR authors when a commit has no GitHub login

### � Other

-   _(docs)_ Switch from MkDocs to Zensical

### Contributors

-   @JP-Ellis

## [pact-python-ffi/0.5.13.0] _2026-11-20_

### 📚 Documentation

-   Use the emphasis-style rule name in disable comments

### Contributors

-   @JP-Ellis

## [pact-python-ffi/0.5.12.1] _2026-10-23_

### 🚀 Features

-   _(ffi)_ Build abi3t wheels for free-threaded Python

### 🐛 Bug Fixes

-   _(ffi)_ Serialise log callback registration

### 🧪 Testing

-   Run the suites on free-threaded Python 3.15
-   _(ffi)_ Measure coverage in subprocess tests

### Contributors

-   @JP-Ellis

## [pact-python-ffi/0.5.12.0] _2026-10-21_

### 🚀 Features

-   Update bindings to Pact FFI 0.5.12

### 🐛 Bug Fixes

-   _(ffi)_ Keep `ffi` and `__version__` bound under lazy imports

### ⚡ Performance

-   _(ffi)_ Write the version file at build time

### ⚙️ Miscellaneous Tasks

-   _(ffi)_ Download pact_ffi from the dist-built release

### Contributors

-   @JP-Ellis

## [pact-python-ffi/0.5.10.0] _2026-10-15_

### 🚀 Features

-   [**breaking**] Remove pact.v2 compatibility module
    > `pact.v2`, the `compat-v2` extra and the `pact-verifier` console script are removed. Migrate to the `pact` API (see MIGRATION.md) or pin `pact-python<4`.
-   Update bindings to Pact FFI 0.5.10

### 📚 Documentation

-   _(ffi)_ Remove duplicated docstring sections

### ⚙️ Miscellaneous Tasks

-   Require python 3.11 or newer

### Contributors

-   @JP-Ellis

## [pact-python-ffi/0.5.8.0] _2026-09-17_

### 🚀 Features

-   Update bindings to Pact FFI 0.5.8

### 🐛 Bug Fixes

-   Declare the plugin log callback as a function pointer

### ⚙️ Miscellaneous Tasks

-   _(ci)_ Skip generic linux_ tags

### Contributors

-   @JP-Ellis

## [pact-python-ffi/0.5.4.1] _2026-07-08_

-   No changes within the FFI; manual bump to create a new wheel with latest `delvewheel` version. See [#1640](https://github.com/pact-foundation/pact-python/issues/1640).

### Contributors

## [pact-python-ffi/0.5.4.0] _2026-05-04_

-   Added `add_interaction_reference`

## [pact-python-ffi/0.5.3.0] _2026-04-16_

### 🚀 Features

-   Removed:
    -   `create_mock_server` (use `create_mock_server_for_transport` instead)
    -   `create_mock_server_for_pact` (use `create_mock_server_for_pact_and_transport` instead)
    -   `verify`
    -   `verifier_cli_args`
-   Added:
    -   `verifier_set_follow_redirects`
    -   `using_plugin_with_delay`
-   Allow iteration over all interactions
-   Implement the Pact class
-   Add handle to pointer conversion
-   Add casting interaction to subtypes
-   Add iterator over all interactions

### 🐛 Bug Fixes

-   Incorrect sync http deletion

### 📚 Documentation

-   Update changelogs

### ⚙️ Miscellaneous Tasks

-   Update non-compliant docstrings and types
-   Upgrade pymdownx extensions
-   Fix json schema url
-   Remove ruff sub-configs
-   Switch to versioningit
-   Ensure pact interactions get deleted
-   Add ruff ignores for tests
-   Refactor ffi tests
-   Remove versioningit, switch to static version in pyproject.toml
-   Minor update to cliff config
-   Replace taplo with tombi

### Contributors

-   @JP-Ellis
-   @Nikhil172913832

## [pact-python-ffi/0.4.28.2] _2025-10-06_

### 📚 Documentation

-   Update changelog for pact-python-ffi/0.4.28.1
-   Fix CI badge links

### ⚙️ Miscellaneous Tasks

-   [**breaking**] Drop python 3.9 add 3.14
    > Python 3.9 is no longer supported.

### Contributors

-   @JP-Ellis

## [pact-python-ffi/0.4.28.1] _2025-08-28_

### 🐛 Bug Fixes

-   _(ffi)_ Make version dynamic

### 📚 Documentation

-   Update changelog for pact-python-ffi/0.4.28.0

### ⚙️ Miscellaneous Tasks

-   Fix sub-project git cliff config
-   _(ffi)_ Clean up data directory

### Contributors

-   @JP-Ellis

## [pact-python-ffi/0.4.28.0] _2025-08-26_

### 🚀 Features

-   _(v3)_ [**breaking**] Remove pact.v3.ffi module
    > `pact.v3.ffi` is removed, and to be replaced by `pact_ffi`. That is, `pact.v3.ffi.$fn` should be replaced by `pact_ffi.$fn`.
-   _(ffi)_ Upgrade lib to 0.4.28

### 🐛 Bug Fixes

-   Allow none in with_metadata

### 📚 Documentation

-   Update changelog for pact-python-ffi/0.4.22.0
-   _(ffi)_ Fix old references to pact.v3.ffi
-   V3 review
-   Update git cliff configuration

### ⚙️ Miscellaneous Tasks

-   _(ffi)_ Cleanup build script
-   Ignore extensions
-   Split out dependencies and tests
-   Support pre and post release tags
-   Remove reference count checks
-   Store hatch venv in .venv

### Contributors

-   @JP-Ellis

## [pact-python-ffi/0.4.22.0] _2025-07-29_

### 🚀 Features

-   _(ffi)_ Add standalone ffi package

### ⚙️ Miscellaneous Tasks

-   Create cli and ffi packages

### Contributors

-   @JP-Ellis

<!-- generated by git-cliff on 2025-10-06-->
