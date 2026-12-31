"""The test cases that `seed` adds, by project slug."""

from dataclasses import dataclass

from tms.features.cases.schemas import CaseCreate, CaseUpdate, Step
from tms.features.shared_steps.schemas import SharedStepCreate

LEO = "leo@example.com"
MIA = "mia@example.com"


@dataclass(frozen=True)
class SampleCase:
    data: CaseCreate
    author: str = MIA
    edits: tuple[tuple[str, CaseUpdate], ...] = ()
    """Who changes the case afterwards, and how. Revisions count up from 1."""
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
