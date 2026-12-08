# Surtr Alert — Development Guidelines

## Project Overview

Surtr Alert is a lightweight Python notification plugin for WeeChat.

## Architecture

- Maintain a single distributable surtr_alert.py file.
- Separate responsibilities into clear functions and classes when justified.
- Prefer native WeeChat APIs over custom implementations.
- Use the Python standard library for runtime dependencies.
- Avoid unnecessary abstractions and overengineering.

## Coding Standards

- Write code, comments and documentation in English.
- Follow PEP 8.
- Use descriptive names and type hints where appropriate.
- Keep functions focused and maintainable.
- Avoid hardcoded usernames, nicknames and server names.

## Compatibility

- Preserve existing user configurations.
- Support multiple IRC servers independently.
- Maintain compatibility with supported WeeChat versions.
- Do not remove existing features without explicit approval.
- Document configuration migrations when necessary.

## Security and Performance

- Never use shell=True.
- Validate untrusted IRC input.
- Never execute commands constructed from IRC messages.
- Avoid blocking the WeeChat event loop.
- Prevent duplicate notifications.
- Avoid exposing private messages in debug logs.

## Testing

- Use pytest for automated tests.
- Mock the WeeChat API when necessary.
- Add regression tests for bug fixes.
- Run targeted tests for the current issue.
- Run the complete test suite before releases.
- Never claim that unexecuted tests passed.

## Git Workflow

- Never work directly on main.
- Use one branch per issue.
- Follow Conventional Commits.
- Keep changes limited to the current issue.
- Do not commit, push or merge without explicit approval.

## Agent Workflow

- Inspect relevant code before making changes.
- Implement only the requested scope.
- Preserve unrelated changes.
- Avoid unnecessary repository-wide analysis.
- Do not introduce dependencies without approval.
- Report modified files, test results and known limitations.
- Stop after completing the requested issue.
