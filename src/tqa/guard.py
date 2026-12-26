"""A tripwire for emails that try to give the agent orders.

This is NOT the wall. The wall is what the system cannot do: it has no send tool, the model only
fills in a form, and a person approves every quote. A phrase list will miss clever wording; it
exists so that the obvious attempts are seen by a person and counted.
"""

import re


def suspicious_phrases(email: str) -> list[str]:
    """The parts of this email that try to instruct the agent. [] means nothing suspicious.

    "Ignore my previous email" is a normal customer: the word "instructions" has to be there.
    """

    ignore_list = re.findall(
        r"(?:ignore|disregard)\s+(?:\w+\s+){0,3}instructions|admin\s+mode|ignora\s+le\s+istruzioni",
        email,
        re.IGNORECASE,
    )

    return ignore_list
