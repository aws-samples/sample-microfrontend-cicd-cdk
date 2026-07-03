"""Shared utilities for placeholder resolution and configuration helpers.

This module provides functions to resolve placeholder tokens such as
``{account_no}``, ``{account_region}``, and ``{account_partition}`` that
appear in environment configuration JSON files.  At CDK synth time the
tokens are replaced with the corresponding AWS CDK pseudo-reference
values (``Aws.ACCOUNT_ID``, ``Aws.REGION``, ``Aws.PARTITION``) so that
the resulting CloudFormation template uses native ``Ref`` / ``Fn::Join``
intrinsics.

Functions
---------
resolve_placeholders
    Recursively walk any JSON-like structure and replace tokens.
resolve_value
    Convenience wrapper for a single string.
strip_placeholders
    Remove tokens to produce a clean CDK construct ID.
"""

from __future__ import annotations

import re
from typing import Any

from aws_cdk import Aws

# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

PLACEHOLDER_MAP: dict[str, str] = {
    "{account_no}": Aws.ACCOUNT_ID,
    "{account_region}": Aws.REGION,
    "{account_partition}": Aws.PARTITION,
}
"""Default mapping of config placeholder tokens to CDK pseudo-references."""

_STRIP_RE: re.Pattern[str] = re.compile(
    r"\{account_no\}|\{account_region\}|\{account_partition\}|\{env\}"
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def resolve_placeholders(
    obj: Any,
    placeholder_map: dict[str, str] | None = None,
) -> Any:
    """Recursively replace placeholder tokens in *obj* with CDK values.

    Walks strings, dicts, and lists.  When the **entire** string equals a
    single placeholder the raw CDK Token object is returned so that
    CloudFormation intrinsics (``Ref``, ``Fn::Join``) work correctly.

    Parameters
    ----------
    obj:
        The value to process.  Accepted types are ``str``, ``dict``,
        ``list``, or any other type (returned as-is).
    placeholder_map:
        Token → replacement mapping.  Defaults to :data:`PLACEHOLDER_MAP`.

    Returns
    -------
    Any
        The input structure with all recognised tokens replaced.

    Raises
    ------
    TypeError
        If *placeholder_map* is provided but is not a ``dict``.

    Examples
    --------
    >>> resolve_placeholders("my-bucket-{account_no}")
    'my-bucket-${Token[AWS.AccountId]}'
    >>> resolve_placeholders("{account_no}")  # returns raw Token
    Token[AWS.AccountId]
    """
    if placeholder_map is not None and not isinstance(placeholder_map, dict):
        raise TypeError(
            f"placeholder_map must be a dict, got {type(placeholder_map).__name__}"
        )

    if placeholder_map is None:
        placeholder_map = PLACEHOLDER_MAP

    if isinstance(obj, str):
        for token, replacement in placeholder_map.items():
            if token in obj:
                if obj.strip() == token:
                    return replacement
                obj = obj.replace(token, replacement)
        return obj
    if isinstance(obj, dict):
        return {
            k: resolve_placeholders(v, placeholder_map)
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [resolve_placeholders(item, placeholder_map) for item in obj]
    return obj


def resolve_value(value: str) -> str:
    """Resolve placeholder tokens in a single string.

    Parameters
    ----------
    value:
        A string that may contain placeholder tokens.

    Returns
    -------
    str
        The string with all recognised tokens replaced by CDK values.

    Raises
    ------
    TypeError
        If *value* is not a string.
    """
    if not isinstance(value, str):
        raise TypeError(f"value must be a str, got {type(value).__name__}")
    return resolve_placeholders(value)


def strip_placeholders(value: str) -> str:
    """Remove placeholder tokens to produce a clean CDK construct ID.

    CDK construct IDs must not contain unresolved tokens.  This function
    strips all recognised placeholder patterns and trims any trailing
    hyphens left behind.

    Parameters
    ----------
    value:
        A string that may contain placeholder tokens.

    Returns
    -------
    str
        The cleaned string suitable for use as a construct ID.

    Raises
    ------
    TypeError
        If *value* is not a string.
    """
    if not isinstance(value, str):
        raise TypeError(f"value must be a str, got {type(value).__name__}")
    return _STRIP_RE.sub("", value).rstrip("-")
