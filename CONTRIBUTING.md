# Contributing to TranslateLive

Thank you for your interest in contributing to TranslateLive! This document provides guidelines and instructions for contributing.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Setup](#development-setup)
- [Making Changes](#making-changes)
- [Testing](#testing)
- [Code Style](#code-style)
- [Submitting Changes](#submitting-changes)
- [Reporting Issues](#reporting-issues)

## Code of Conduct

This project follows a standard code of conduct:

- Be respectful and inclusive
- Welcome newcomers and help them get started
- Focus on constructive feedback
- Respect differing viewpoints and experiences

## Getting Started

1. Fork the repository on GitHub
2. Clone your fork locally:
   ```bash
   git clone https://github.com/YOUR_USERNAME/TranslateLive.git
   cd TranslateLive
   ```
3. Add the upstream repository:
   ```bash
   git remote add upstream https://github.com/ORIGINAL_OWNER/TranslateLive.git
   ```

## Development Setup

### Prerequisites

- Python 3.11 or higher
- Redis 6.0+ (for integration tests)
- Docker and Docker Compose (optional, recommended)

### Environment Setup

```bash
# Create a virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install development dependencies
pip install -r requirements/dev.txt

# Copy environment template
cp .env.example .env
# Edit .env with your API keys (for testing)

# Run tests to verify setup
make test
```

### Running Locally

```bash
# Start Redis (if not using Docker)
redis-server

# Or use Docker Compose for all services
docker-compose up -d

# Run the application
make run
# Or directly:
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Making Changes

### Branch Naming

Use descriptive branch names:

- `feature/add-websocket-compression` - New features
- `fix/circuit-breaker-timeout` - Bug fixes
- `docs/update-architecture` - Documentation
- `refactor/simplify-audio-buffer` - Code refactoring
- `test/add-integration-tests` - Test additions

### Commit Messages

Follow conventional commit format:

```
<type>(<scope>): <subject>

<body>

<footer>
```

**Types:**
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation changes
- `style`: Code style changes (formatting, etc.)
- `refactor`: Code refactoring
- `test`: Adding or updating tests
- `chore`: Maintenance tasks

**Examples:**
```
feat(translation): add support for context pruning

Implement token budget management for LLM context to reduce costs
and improve latency. Context is now limited to 500 tokens.

Closes #123
```

```
fix(websocket): prevent connection leak on client disconnect

Previously, connections weren't properly cleaned up when clients
disconnected abruptly. This adds proper cleanup in the exception handler.

Fixes #456
```

## Testing

### Running Tests

```bash
# Run all tests
make test

# Run specific test suites
make test-unit          # Fast unit tests only
make test-integration   # Integration tests (requires Redis)

# Run with coverage
make test-cov

# Run load tests
make test-load
```

### Writing Tests

- **Unit tests**: Test individual components in isolation
  - Location: `tests/unit/`
  - Mock external dependencies
  - Should run in <10 seconds total

- **Integration tests**: Test component interactions
  - Location: `tests/integration/`
  - May use real Redis instance
  - Mark with `@pytest.mark.requires_redis`

- **Load tests**: Test performance under load
  - Location: `tests/load/`
  - Use Locust for WebSocket simulation

**Example Test:**

```python
import pytest
from app.core.audio_buffer import AudioBuffer

class TestAudioBuffer:
    @pytest.mark.asyncio
    async def test_add_chunk(self):
        buffer = AudioBuffer(max_duration_ms=2000)
        chunk = b"x" * 1280  # 40ms chunk

        await buffer.add_chunk(chunk)

        stats = await buffer.get_stats()
        assert stats.chunk_count == 1
        assert stats.total_size == 1280
```

## Code Style

### Python Style Guide

We follow [PEP 8](https://pep8.org/) with some modifications:

- Line length: 100 characters (not 79)
- Use type hints for all function signatures
- Use docstrings for public APIs
- Prefer explicit over implicit

### Tools

```bash
# Format code with Black
make format

# Run linter (ruff)
make lint

# Type checking (mypy)
make typecheck
```

### Import Order

```python
# 1. Standard library
import asyncio
import json
from datetime import datetime

# 2. Third-party
import redis
from fastapi import FastAPI
from pydantic import BaseModel

# 3. Local application
from app.config import settings
from app.core.pipeline import TranslationPipeline
```

### Code Organization

- Keep files focused and <500 lines
- Use clear, descriptive names
- Group related functionality
- Add comments for complex logic, not obvious code

**Good:**
```python
async def calculate_retry_delay(attempt: int) -> float:
    """Calculate exponential backoff delay with jitter."""
    base_delay = 2 ** attempt
    jitter = random.uniform(0, base_delay * 0.1)
    return min(base_delay + jitter, 60.0)
```

**Bad:**
```python
async def calc_delay(a: int) -> float:  # What delay? For what?
    # Calculate delay
    d = 2 ** a
    j = random.uniform(0, d * 0.1)
    return min(d + j, 60.0)
```

## Submitting Changes

### Pull Request Process

1. **Update your fork:**
   ```bash
   git fetch upstream
   git rebase upstream/main
   ```

2. **Make your changes:**
   ```bash
   git checkout -b feature/my-awesome-feature
   # ... make changes ...
   git add .
   git commit -m "feat: add awesome feature"
   ```

3. **Run tests and linters:**
   ```bash
   make test lint
   ```

4. **Push to your fork:**
   ```bash
   git push origin feature/my-awesome-feature
   ```

5. **Create Pull Request:**
   - Go to GitHub and create a PR from your fork
   - Fill in the PR template
   - Link related issues

### Pull Request Guidelines

- **Title**: Clear, descriptive (follows conventional commit format)
- **Description**: Explain what and why, not just how
- **Tests**: Add tests for new features or bug fixes
- **Documentation**: Update README, docs, or docstrings if needed
- **Size**: Keep PRs focused and reasonably sized (<500 lines preferred)

### PR Review Process

1. Automated checks must pass (tests, linting, type checking)
2. At least one maintainer approval required
3. Address review comments
4. Maintainer merges (squash and merge)

## Reporting Issues

### Bug Reports

Use the bug report template and include:

- **Description**: Clear description of the bug
- **Steps to Reproduce**: Minimal steps to reproduce
- **Expected Behavior**: What should happen
- **Actual Behavior**: What actually happens
- **Environment**: OS, Python version, dependencies
- **Logs**: Relevant error messages or logs

### Feature Requests

- **Use Case**: Describe the problem this solves
- **Proposed Solution**: Your idea for implementation
- **Alternatives**: Other approaches you considered
- **Additional Context**: Any other relevant information

## Areas for Contribution

We welcome contributions in these areas:

- **Features**: Check the [Roadmap](README.md#roadmap) for planned features
- **Bug Fixes**: See [Issues](https://github.com/OWNER/TranslateLive/issues) labeled `bug`
- **Documentation**: Improve guides, add examples, fix typos
- **Tests**: Increase coverage, add edge cases
- **Performance**: Optimize hot paths, reduce latency
- **DevOps**: Improve CI/CD, deployment, monitoring

## Questions?

- **General Questions**: Open a [Discussion](https://github.com/OWNER/TranslateLive/discussions)
- **Bug Reports**: Open an [Issue](https://github.com/OWNER/TranslateLive/issues)
- **Security Issues**: Email security@example.com (do not open public issue)

---

Thank you for contributing to TranslateLive! 🎉
