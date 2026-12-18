"""
What each employee may do in each section of Ilusia, as the Ilusia service decides it
(ilusia_sales_manager/server/permissions.mjs). This API only checks and keeps them; the Ilusia
service refuses what they do not allow.

Each section has levels, from least to most: `none` (the section is not shown), `view` (it is
shown, but nothing in it can be changed) and `edit` (everything in it can be done). An
administrator may do everything, and so may a user without permissions saved, as every one before
they existed. Saved permissions that are not valid give nothing at all: a mistake never opens every
section.
"""

from typing import Any

# The sections and their levels, from least to most, in the order of the menu.
SECTIONS: dict[str, tuple[str, ...]] = {
    "sales": ("none", "view", "edit"),
    "orders": ("none", "view", "edit"),
    "inventory": ("none", "view", "edit"),
    "customers": ("none", "view", "edit"),
    "discounts": ("none", "view", "edit"),
    "cash": ("none", "view", "edit"),
    "reports": ("none", "view"),
    "history": ("none", "view"),
    "backups": ("none", "view", "edit"),
}


def all_permissions() -> dict[str, str]:
    """Every section at its highest level."""
    return {section: levels[-1] for section, levels in SECTIONS.items()}


def no_permissions() -> dict[str, str]:
    """Every section at its lowest level, `none`."""
    return {section: levels[0] for section, levels in SECTIONS.items()}


def checked_permissions(value: object, current: object = None) -> dict[str, str] | None:
    """
    The permissions to save, from what the screen sent: only known sections and levels. Sections
    left out keep their level in `current`, or the highest one. `None` if not valid.
    """
    if not isinstance(value, dict):
        return None
    result = {**all_permissions(), **(current if isinstance(current, dict) else {})}
    for section, level in value.items():
        # Only strings: in JavaScript, `includes` never finds `true` among the level names.
        if section not in SECTIONS or not isinstance(level, str) or level not in SECTIONS[section]:
            return None
        result[section] = level
    return result


def permissions_of(user: dict[str, Any]) -> dict[str, str]:
    """
    What a user may do: everything for an administrator, or for an employee without permissions
    saved; for any other employee, what was saved, or nothing if it is not valid.
    """
    if user.get("role") == "admin":
        return all_permissions()
    saved = user.get("permissions")
    if saved is None:
        return all_permissions()
    return checked_permissions(saved) or no_permissions()
