"""The test cases that `seed` adds, by project slug."""

from dataclasses import dataclass

from tms.features.cases.schemas import CaseCreate, CaseUpdate, Step
from tms.features.reviews.schemas import ReviewCreate, ReviewSubmit
from tms.features.shared_steps.schemas import SharedStepCreate

LEO = "leo@example.com"
MIA = "mia@example.com"


@dataclass(frozen=True)
class SampleCase:
    data: CaseCreate
    author: str = MIA
    edits: tuple[tuple[str, CaseUpdate | ReviewSubmit | ReviewCreate], ...] = ()
    """Who changes or reviews the case afterwards, and how. Revisions count up from 1 with
    each change, but not with a review."""
    archived: bool = False
    starts_with: str | None = None
    """The name of the sample shared step that comes before the steps in `data`."""


@dataclass(frozen=True)
class SampleSharedStep:
    data: SharedStepCreate
    author: str = MIA
    archived: bool = False


def _step(action: str, expected: str = "", data: str = "") -> Step:
    return Step(action=action, expected=expected, data=data)


PAY = [
    _step("Open the cart", "The total is shown"),
    _step("Choose the saved card", "The last four digits are shown", "Visa ending in 4242"),
    _step("Confirm the payment", "The order confirmation opens"),
]

CANCEL = [
    _step("Open the order", "Cancel order can be selected"),
    _step("Select Cancel order", "The order is cancelled"),
    _step("Look at the email", "It says that the money comes back"),
]

SIGN_IN = "Sign in as a customer"
FILL_CART = "Put a product in the cart"

SHARED_STEPS: dict[str, list[SampleSharedStep]] = {
    "web-shop": [
        SampleSharedStep(
            SharedStepCreate(
                name=SIGN_IN,
                steps=[
                    _step("Open the shop", "The home page is shown"),
                    _step("Select Sign in", "The app asks for the email and the password"),
                    _step(
                        "Enter the email and the password",
                        "The name of the customer is at the top",
                        "customer@example.com",
                    ),
                ],
            )
        ),
        SampleSharedStep(
            SharedStepCreate(
                name=FILL_CART,
                steps=[
                    _step("Search for a product", "The product is in the results", "running shoe"),
                    _step("Open it and select Add to cart", "The cart shows 1 product"),
                ],
            ),
            author=LEO,
        ),
        SampleSharedStep(
            SharedStepCreate(
                name="Close the cookie banner",
                steps=[_step("Select Accept all", "The banner disappears")],
            ),
            archived=True,
        ),
    ],
    "mobile-app": [],
}

CASES: dict[str, list[SampleCase]] = {
    "web-shop": [
        SampleCase(
            CaseCreate(
                title="Pay with a saved card",
                tags=["checkout", "payments", "smoke"],
                preconditions="The customer has one saved card.",
                steps=PAY[:2],
                priority="high",
                status="active",
            ),
            edits=(
                (MIA, CaseUpdate(revision=1, steps=PAY)),
                (
                    LEO,
                    CaseUpdate(
                        revision=2,
                        preconditions="The customer is signed in and has one saved card.",
                        priority="critical",
                    ),
                ),
            ),
        ),
        SampleCase(
            CaseCreate(
                title="Sign in with a wrong password",
                tags=["account", "smoke"],
                steps=[
                    _step("Open the sign-in page"),
                    _step("Enter a wrong password", "A message says that sign-in failed"),
                ],
                priority="high",
                status="active",
            ),
        ),
        SampleCase(
            CaseCreate(
                title="Add a product to the cart",
                tags=["cart", "smoke"],
                steps=[
                    _step("Open a product page", "The price and the stock are shown"),
                    _step("Select Add to cart", "The cart shows 1 product"),
                ],
                kind="automated",
                status="active",
            ),
            edits=((MIA, CaseUpdate(revision=1, title="Add a product to an empty cart")),),
        ),
        SampleCase(
            CaseCreate(
                title="Remove the last product from the cart",
                tags=["cart"],
                preconditions="The cart holds one product.",
                steps=[_step("Remove the product", "The cart says that it is empty")],
                kind="automated",
                status="active",
            ),
        ),
        SampleCase(
            CaseCreate(
                title="Use an expired discount code",
                tags=["cart", "payments"],
                steps=[
                    _step("Enter the code in the cart", "The code is refused", "SUMMER25"),
                    _step("Look at the total", "The total did not change"),
                ],
            ),
        ),
        SampleCase(
            CaseCreate(
                key="SHOP-T101",
                title="Find a product by a part of its name",
                tags=["catalog"],
                preconditions="The catalog has a product called Trail running shoe.",
                steps=[_step("Search for the text", "The product is in the results", "running")],
                status="active",
            ),
            author=LEO,
        ),
        SampleCase(
            CaseCreate(
                title="Go through the checkout with the keyboard only",
                tags=["accessibility", "checkout"],
                steps=[
                    _step("Go to the checkout with the Tab key", "The focus is always visible"),
                    _step("Fill in the address and continue", "The payment step opens"),
                    _step("Confirm with Enter", "The order confirmation opens"),
                ],
                priority="high",
            ),
        ),
        SampleCase(
            CaseCreate(
                title="Send the order confirmation by email",
                tags=["orders"],
                steps=[
                    _step("Place an order", "An email arrives within 5 minutes"),
                    _step("Compare the email with the order", "Products and total are the same"),
                ],
                kind="automated",
                status="active",
            ),
        ),
        SampleCase(
            CaseCreate(
                title="Return a product within 30 days",
                tags=["orders"],
                preconditions="A delivered order that is 10 days old.",
                steps=[
                    _step("Open the order and select Return", "The reasons are offered"),
                    _step("Choose a reason and send", "A return label can be downloaded"),
                ],
            ),
            author=LEO,
        ),
        SampleCase(CaseCreate(title="Show prices in another currency", priority="low")),
        SampleCase(
            CaseCreate(
                title="Change the delivery address of an open order",
                tags=["orders"],
                steps=[_step("Open the order and change the address", "The new address is shown")],
            ),
        ),
        SampleCase(
            CaseCreate(
                title="Pay by fax",
                tags=["payments"],
                steps=[_step("Print the order form and fax it", "The order appears")],
                priority="low",
                status="active",
            ),
            author=LEO,
            archived=True,
        ),
        # New ones go last: the keys of the ones above are counted.
        SampleCase(
            CaseCreate(
                title="Restablecer la contraseña",
                tags=["account"],
                preconditions="The shop is shown in Spanish.",
                steps=[
                    _step("Select ¿Olvidaste tu contraseña?", "The app asks for the email"),
                    _step("Enter the email and send", "An email with a link arrives"),
                ],
            ),
        ),
        SampleCase(
            CaseCreate(
                title="Change the password of an account",
                tags=["account"],
                steps=[
                    _step("Open the account and select Change password", "Two fields are shown"),
                    _step("Enter the old and a new password", "A message says that it was saved"),
                ],
                status="active",
            ),
            starts_with=SIGN_IN,
        ),
        SampleCase(
            CaseCreate(
                title="See the orders of the last year",
                tags=["account", "orders"],
                steps=[_step("Open the account and select Orders", "The newest order is first")],
                status="active",
            ),
            author=LEO,
            starts_with=SIGN_IN,
        ),
        SampleCase(
            CaseCreate(
                title="Pay by bank transfer",
                tags=["checkout", "payments"],
                steps=[
                    _step("Go to the checkout and choose Bank transfer", "The account is shown"),
                    _step("Confirm the order", "The order waits for the payment"),
                ],
                priority="high",
                status="active",
            ),
            starts_with=FILL_CART,
        ),
        SampleCase(
            CaseCreate(
                title="Change the number of products in the cart",
                tags=["cart"],
                steps=[_step("Set the number to 3", "The total is three times the price")],
            ),
            starts_with=FILL_CART,
        ),
        # One in each state of a review, and one that was edited after its approval.
        SampleCase(
            CaseCreate(
                title="Pay with a gift card",
                tags=["checkout", "payments"],
                steps=[
                    _step("Go to the checkout and choose Gift card", "The app asks for the code"),
                    _step("Enter the code", "The total goes down", "GIFT-1234"),
                ],
                priority="high",
                status="active",
            ),
            edits=((MIA, ReviewSubmit(version=1, comment="New payment method")),),
        ),
        SampleCase(
            CaseCreate(
                title="Cancel an order before it is sent",
                tags=["orders"],
                preconditions="An order that is not sent yet.",
                steps=CANCEL,
                priority="high",
                status="active",
            ),
            edits=(
                (MIA, ReviewSubmit(version=1)),
                (LEO, ReviewCreate(version=1, decision="approve")),
                (
                    MIA,
                    CaseUpdate(
                        revision=1,
                        preconditions="An order that is paid and not sent yet.",
                        steps=[
                            CANCEL[0],
                            _step("Select Cancel order", "The app asks for a reason"),
                            _step("Choose a reason and confirm", "The order is cancelled"),
                            CANCEL[2],
                        ],
                    ),
                ),
                (MIA, ReviewSubmit(version=2, comment="The app now asks for a reason")),
            ),
        ),
        SampleCase(
            CaseCreate(
                title="Write a review of a product",
                tags=["catalog"],
                steps=[_step("Open a product and write a review", "It works")],
            ),
            edits=(
                (MIA, ReviewSubmit(version=1)),
                (
                    LEO,
                    ReviewCreate(
                        version=1,
                        decision="request_changes",
                        comment="Say what should be on the page after sending the review.",
                    ),
                ),
            ),
        ),
        SampleCase(
            CaseCreate(
                title="Download an invoice",
                tags=["account", "orders"],
                steps=[_step("Open an order and select Invoice", "A PDF with the order opens")],
                status="active",
            ),
            edits=(
                (MIA, ReviewSubmit(version=1)),
                (LEO, ReviewCreate(version=1, decision="approve", comment="Clear and complete")),
            ),
        ),
        SampleCase(
            CaseCreate(
                title="Subscribe to the newsletter",
                tags=["account"],
                steps=[_step("Enter the email at the bottom of the page", "A message thanks")],
                status="active",
            ),
            author=LEO,
            edits=(
                (LEO, ReviewSubmit(version=1)),
                (LEO, ReviewCreate(version=1, decision="approve")),
                (
                    MIA,
                    CaseUpdate(
                        revision=1,
                        steps=[
                            _step("Enter the email at the bottom of the page", "A message thanks"),
                            _step("Open the email and confirm", "A page says that it worked"),
                        ],
                    ),
                ),
            ),
        ),
        # For the export: a spreadsheet must not run this, and an import must not change it.
        SampleCase(
            CaseCreate(
                title="=1+1 in the order notes stays text",
                tags=["orders"],
                preconditions='A customer called "José Ñuñez" is signed in.\nThe cart is full.',
                steps=[
                    _step("Type the text into the notes", "Nothing is calculated", "=1+1"),
                    _step("Add a line that starts with a sign", "Both are shown", "'=1+1"),
                    _step("Confirm the order", '- the text is there\n- it says "=1+1"'),
                ],
                status="active",
            ),
            author=LEO,
        ),
    ],
    "mobile-app": [
        SampleCase(
            CaseCreate(
                title="Open the app without a connection",
                tags=["offline", "smoke"],
                preconditions="Flight mode is on.",
                steps=[_step("Open the app", "The last orders are shown with a notice")],
                priority="high",
                status="active",
            ),
        ),
        SampleCase(
            CaseCreate(
                title="Sign in with a fingerprint",
                tags=["account"],
                steps=[
                    _step("Open the app", "The app asks for the fingerprint"),
                    _step("Use a finger that is not registered", "The app asks for the password"),
                ],
            ),
            author=LEO,
        ),
        SampleCase(
            CaseCreate(
                title="Open an order from a notification",
                tags=["orders"],
                steps=[_step("Tap the notification", "The order opens")],
                kind="automated",
            ),
        ),
    ],
}
