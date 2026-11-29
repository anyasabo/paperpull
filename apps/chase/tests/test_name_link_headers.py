"""The personal statements view where each card's header is a name link.

Seen live on 2026-11-28 at #/dashboard/mydocs/documents/STATEMENTS/<account id>.
The header of each card is a plain button, `accounts-name-link-button-<id>`,
with an empty aria-label and no aria-expanded. Its visible text names the
card, "EXAMPLE ONE (...0001)". The route names the account the page shows,
and only that card's section draws its table. Each row has a date-only
"<date> Download" button. Before this, a button was bound to its card only
through a header whose aria-expanded was "true", so every row of this view
was passed over, and Discover listed nothing it could save.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import chase_site as site


DASHBOARD = "https://secure.chase.com/web/auth/dashboard"
ROUTE = DASHBOARD + "#/dashboard/mydocs/documents/STATEMENTS/"
CARDS = {"111": "EXAMPLE ONE (...0001)", "222": "EXAMPLE TWO (...0002)"}
DATES = ("Nov 13, 2032", "Oct 13, 2032")


def card_section(account_id, name):
    rows = "".join(
        f'<tr><td><button type="button" aria-label="{d} Download"></button></td></tr>'
        for d in DATES)
    return f"""
      <x-card-item data-account="{account_id}">
        <template shadowrootmode="open">
          <div role="heading" aria-level="3"><slot name="title"></slot></div>
          <div class="panel"><slot></slot></div>
        </template>
        <button slot="title" type="button" aria-label=""
                data-testid="accounts-name-link-button-{account_id}"
                id="accounts-name-link-button-{account_id}"><span>{name}</span></button>
        <div class="rows" hidden><table><tbody>{rows}</tbody></table></div>
      </x-card-item>
    """


def fixture_page():
    sections = "".join(card_section(i, n) for i, n in CARDS.items())
    return f"""<!doctype html><main>{sections}</main><script>
      window.headerClicks = [];
      function show() {{
        const shown = location.hash.split('/').pop();
        for (const item of document.querySelectorAll('x-card-item')) {{
          item.querySelector('.rows').hidden = item.dataset.account !== shown;
        }}
      }}
      for (const header of document.querySelectorAll('[data-testid^="accounts-name-link-button-"]')) {{
        header.addEventListener('click', () => {{
          window.headerClicks.push(header.id);
          location.hash = '#/dashboard/overview/account/' +
              header.closest('x-card-item').dataset.account;
        }});
      }}
      window.addEventListener('hashchange', show);
      show();
    </script>"""


@pytest.fixture
def statements():
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as driver:
        try:
            browser = driver.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND"])
        except pw.Error as exc:
            pytest.skip(f"no browser to drive: {exc}")
        context = browser.new_context(service_workers="block")
        context.route("**/*", lambda route: route.abort())
        context.route(DASHBOARD, lambda route: route.fulfill(
            content_type="text/html", body=fixture_page()))
        page = context.new_page()
        wait = page.wait_for_timeout
        page.wait_for_timeout = lambda ms: wait(min(ms, 25))
        page.goto(ROUTE + "111")
        yield page
        browser.close()


def test_the_name_link_headers_are_the_cards(statements):
    assert [label for _, label in site.card_accordions(statements)] == list(CARDS.values())
    assert site.document_center_drawn(statements)


def test_each_shown_row_is_bound_to_the_card_whose_section_holds_it(statements):
    buttons, incomplete = site._statement_buttons(statements)
    assert not incomplete
    assert sorted(buttons) == [(CARDS["111"], "2032-10-13"), (CARDS["111"], "2032-11-13")]
    assert all(len(controls) == 1 for controls in buttons.values())


def test_the_card_the_route_shows_is_read_without_a_press(statements):
    listed = site.read_card_rows(statements, CARDS["111"])
    assert sorted(d["date"] for d in listed) == ["2032-10-13", "2032-11-13"]
    assert not listed.passed_over
    # A press on the name link of the card already shown would gain nothing,
    # and on a header that toggles its section it would close it.
    assert statements.evaluate("window.headerClicks") == []


def test_another_card_is_passed_over_and_its_name_link_never_pressed(statements):
    # Live on 2026-11-28, a press on a name link opened that account's own
    # page (account detail, transactions), not its statements, and every
    # card after it read nothing. Its card is a part of the list not read.
    listed = site.read_card_rows(statements, CARDS["222"])
    assert statements.evaluate("window.headerClicks") == []
    assert statements.url.endswith("/STATEMENTS/111")
    assert list(listed) == []
    assert listed.passed_over == ("card",)
