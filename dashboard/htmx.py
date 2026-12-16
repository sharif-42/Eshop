from django.http import HttpResponse


def is_htmx(request) -> bool:
    """
    True for a request htmx sent to swap part of a page (it sets ``HX-Request: true``). False for
    htmx restoring a page from history, which needs the whole page.
    """
    return (request.headers.get("HX-Request") == "true"
            and request.headers.get("HX-History-Restore-Request") != "true")


def hx_redirect(url) -> HttpResponse:
    """Make htmx load ``url`` as a full page, instead of swapping a redirected page into a fragment."""
    response = HttpResponse()
    response["HX-Redirect"] = url
    return response
