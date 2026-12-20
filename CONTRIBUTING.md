# Contributing to tgpack

Thank you for your interest in contributing to **tgpack**! Whether you're fixing a bug, improving documentation, or introducing a new feature, your contributions are welcome.

This guide outlines the project's development standards, contribution workflow, and requirements for submitting changes. Please read it before opening an issue or submitting a pull request to ensure your contribution aligns with the project's goals and conventions.

## 1. Project Guidelines

All contributions must adhere to the following principles:

- **Python Compatibility:** All new and modified code must maintain compatibility with the Python versions supported by **tgpack**.
- **Zero Runtime Dependencies:** **tgpack** relies exclusively on the Python standard library. Do not introduce third-party runtime dependencies.
- **Backward Compatibility:** Breaking changes to the public API or wire format are not permitted through community contributions. All changes must remain compatible with the `MAJOR.x` release series. Major-version changes and breaking modifications are reserved for the maintainer.
- **In-Memory Processing Only:** All operations must work exclusively with in-memory bytes. Do not introduce filesystem access, network requests, or other forms of I/O.
- **Safe Deserialization:** Never use unsafe execution or deserialization mechanisms, including `eval`, `exec`, or `pickle`.

These principles are fundamental to **tgpack** and must be respected by every contribution.

## 2. Development Environment Setup

### Prerequisites

- Python 
- Git
- pip

**Important:** Contributors must use the latest available stable Python version for development and testing. This helps ensure compatibility with modern development tools, including Black and other formatting and linting utilities.

### Clone the Repository

Fork the repository, then clone your fork:

```bash
git clone https://github.com/adasThePrime/tgpack.git
cd tgpack
```

### Install Development Tools

Install the project in editable mode and set up the formatting tools:

```bash
pip install -e .
pip install black isort
```

**VS Code:** The repository includes `.vscode/settings.json` and `.vscode/extensions.json`, which provide preconfigured editor settings and recommended extensions.

## 3. Code Style and Conventions

Please maintain consistency with the existing codebase when introducing or modifying code.

### Formatting

- Follow PEP 8 conventions.
- Keep lines within an 88-character limit.
- Use **Black** for code formatting and **isort** for import organization.

Run the following commands before committing:

```bash
isort tgpack
black tgpack
```

### Type Annotations and Documentation

- Include appropriate type annotations for new and modified code.
- Document APIs using NumPy-style docstrings.
- Docstrings should include relevant sections such as `Parameters`, `Returns`, and `Raises`.

### Public API and Exports

When introducing new high-level public functionality:

- Export the appropriate symbols through `tgpack/__init__.py`.
- Update the `__all__` declaration accordingly.
- Add documentation for the new functionality to `README.md`.

## 4. Branching and Contribution Workflow

All development and community contributions must target the **`dev`** branch.

The `main` branch is reserved for released PyPI versions and should not be used as the base for feature development.

### Step 1: Create a Feature Branch

Start by synchronizing your local `dev` branch with the upstream repository:

```bash
git checkout dev
git pull origin dev
git checkout -b feat/short-description
```

Use a descriptive branch name that reflects the purpose of your contribution.

### Step 2: Follow Conventional Commits

All commits must follow the [Conventional Commits](https://www.conventionalcommits.org/) specification.

The following commit types are permitted:

| Type | Purpose |
|---|---|
| `feat` | Introduces a new feature or capability. |
| `fix` | Fixes a bug or incorrect behavior. |
| `perf` | Improves performance without changing intended functionality. |
| `docs` | Adds or updates documentation. |
| `refactor` | Restructures code without changing its behavior. |
| `chore` | Handles maintenance and repository-related tasks. |
| `style` | Makes formatting, whitespace, or code-style changes without affecting functionality. |

Example:

```bash
feat(fields): add Date
```

Choose the commit type that best describes the changes being introduced.

### Step 3: Submit a Pull Request

Once your changes are ready:

1. Ensure your code follows the project's conventions.
2. Run the required formatting tools.
3. Commit your changes using an approved Conventional Commit type.
4. Push your branch to your fork.
5. Open a pull request against the upstream repository's **`dev`** branch.

Provide a clear description of what changed, why the change is necessary, and any relevant context that will help with the review.

Pull requests targeting `main` are not part of the normal contribution workflow.

## 5. Reporting Bugs and Requesting Improvements

If you encounter a bug or identify an opportunity to improve **tgpack**, please open an issue through [GitHub Issues](https://github.com/adasThePrime/tgpack/issues).

When reporting an issue, include:

- **Python version:** The Python version you're using.
- **tgpack version:** The installed version of the package.
- **Reproducible Example:** A minimal code example that demonstrates the problem.
- **Expected Behavior:** What you expected the code to do.
- **Actual Behavior:** What happened instead.

For bug reports, provide the smallest reproducible example possible. This makes it easier to identify the root cause and verify a potential fix.

## 7. Final Notes

Before submitting a contribution, make sure it:

- Maintains compatibility with the Python versions supported by **tgpack**.
- Uses the latest available stable Python version for development and testing.
- Respects the zero-runtime-dependency requirement.
- Preserves backward compatibility with the `MAJOR.x` series.
- Avoids filesystem access, network calls, and unsafe deserialization.
- Follows the established coding and documentation conventions.
- Targets the `dev` branch.
- Uses an approved Conventional Commit type.
- Follows responsible disclosure practices when reporting security vulnerabilities.

Thank you for helping improve **tgpack**. Every contribution, regardless of size, helps make the project better!