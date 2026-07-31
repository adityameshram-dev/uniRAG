from django import template

register = template.Library()


@register.filter
def initials(full_name):
    """
    Convert full name to initials.

    Examples:
    Dnyanesh Kalbandhe -> DK
    Aditya Meshram -> AM
    Rohit -> R
    John David Smith -> JS
    """

    if not full_name:
        return ""

    words = full_name.strip().split()

    if len(words) == 1:
        return words[0][0].upper()

    return (words[0][0] + words[-1][0]).upper()
@register.filter
def avatar_color(full_name):


    colors = [
        "#2563EB",
        "#7C3AED",
        "#059669",
        "#DC2626",
        "#D97706",
        "#DB2777",
        "#0891B2",
        "#4F46E5",
        "#16A34A",
        "#EA580C",
    ]

    if not full_name:
        return colors[0]

    value = 0

    for char in full_name:
        value = value * 31 + ord(char)


    return colors[value % len(colors)]
