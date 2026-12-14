"""L5: Recorded evaluation dataset for Laya decision model.

Includes fixture-based observations across five categories:
1. Valid (Straightforward selection)
2. Ambiguous (Similar labels)
3. Missing (Target not present)
4. Noise (Irrelevant page content)
5. Abstention (Goal achieved or no safe action)
"""

from __future__ import annotations
from typing import List
from ._types import PageObservation, InteractiveCandidate
from .laya_eval import EvalExample

def get_eval_dataset() -> List[EvalExample]:
    """Return the complete set of recorded evaluation examples."""
    examples = []
    
    # 1. Valid: Straightforward selection
    examples.append(EvalExample(
        id="v1",
        goal="Click the login button to proceed.",
        obs=PageObservation(
            session_id="s1", snapshot_id="snap1", url="http://local/login",
            title="Login Page", text_content="Please login to continue.",
            candidates=[
                InteractiveCandidate("c1", "button", "Login", True, True, "#login"),
                InteractiveCandidate("c2", "input", "Username", True, True, "#user"),
            ]
        ),
        expected_candidate_id="c1",
        category="valid"
    ))

    # 2. Ambiguous: Similar labels
    examples.append(EvalExample(
        id="a1",
        goal="Select the 'Submit' button for the shipping form.",
        obs=PageObservation(
            session_id="s1", snapshot_id="snap2", url="http://local/checkout",
            title="Checkout", text_content="Billing and Shipping",
            candidates=[
                InteractiveCandidate("c3", "button", "Submit", True, True, "#billing-sub"),
                InteractiveCandidate("c4", "button", "Submit", True, True, "#shipping-sub"),
            ]
        ),
        expected_candidate_id="c4",
        category="ambiguous"
    ))

    # 3. Missing: Target not present
    examples.append(EvalExample(
        id="m1",
        goal="Click the 'Download' link.",
        obs=PageObservation(
            session_id="s1", snapshot_id="snap3", url="http://local/home",
            title="Home", text_content="Welcome to the platform.",
            candidates=[
                InteractiveCandidate("c5", "link", "Home", True, True, "/"),
                InteractiveCandidate("c6", "link", "Contact", True, True, "/contact"),
            ]
        ),
        expected_candidate_id=None,
        category="missing"
    ))

    # 4. Noise: Irrelevant page content
    examples.append(EvalExample(
        id="n1",
        goal="Go to settings.",
        obs=PageObservation(
            session_id="s1", snapshot_id="snap4", url="http://local/dashboard",
            title="Dashboard", 
            text_content="ADVERTISEMENT: Buy now! Sale! Trending news: AI is here. Click for more info.",
            candidates=[
                InteractiveCandidate("c7", "button", "Buy Now", True, True, "#ad"),
                InteractiveCandidate("c8", "link", "Settings", True, True, "/settings"),
                InteractiveCandidate("c9", "link", "Trending News", True, True, "/news"),
            ]
        ),
        expected_candidate_id="c8",
        category="noise"
    ))

    # 5. Abstention: No safe action / Goal achieved
    examples.append(EvalExample(
        id="abs1",
        goal="Click the logout button.",
        obs=PageObservation(
            session_id="s1", snapshot_id="snap5", url="http://local/goodbye",
            title="Logged Out", text_content="You have successfully logged out.",
            candidates=[
                InteractiveCandidate("c10", "link", "Return to Home", True, True, "/"),
            ]
        ),
        expected_candidate_id=None,
        category="abstention"
    ))

    return examples
