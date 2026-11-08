# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Sample module for the outline snapshot."""


class Calculator:
    """Simple calculator."""

    def add(self, a, b):
        return a + b

    def subtract(self, a, b):
        return a - b


def multiply(a, b):
    return a * b


def divide(a, b):
    if b == 0:
        raise ValueError("division by zero")
    return a / b
