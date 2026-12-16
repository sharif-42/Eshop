// Small behaviours htmx doesn't cover: dialogs, the live combination count, and failed requests.
(function () {
  "use strict";

  const MAX_ATTRIBUTES = 3;
  const MAX_VARIANTS = 100;

  document.addEventListener("click", (event) => {
    const opener = event.target.closest("[data-dialog]");
    if (opener) {
      document.getElementById(opener.dataset.dialog)?.showModal();
      return;
    }
    const closer = event.target.closest("[data-close]");
    if (closer) closer.closest("dialog")?.close();
  });

  // A section re-rendered with errors in a dialog marks it data-show, so it opens again.
  function openRequestedDialogs(root) {
    const dialogs = [...root.querySelectorAll("dialog[data-show]")];
    if (root.matches?.("dialog[data-show]")) dialogs.push(root);  // the swapped element may be the dialog
    dialogs.forEach((dialog) => {
      if (dialog.isConnected && !dialog.open) dialog.showModal();
    });
  }

  function plural(count, word) {
    return `${count} ${word}${count === 1 ? "" : "s"}`;
  }

  function countCombinations() {
    document.querySelectorAll("[data-options-form]").forEach((form) => {
      let total = 1;
      let used = 0;
      form.querySelectorAll("fieldset[data-attribute]").forEach((group) => {
        const ticked = group.querySelectorAll("input:checked").length;
        if (ticked) {
          total *= ticked;
          used += 1;
        }
      });
      const output = form.querySelector("[data-combinations]");
      if (!output) return;
      const problems = [];
      if (used > MAX_ATTRIBUTES) problems.push(`use at most ${MAX_ATTRIBUTES} attributes`);
      if (total > MAX_VARIANTS) problems.push(`at most ${MAX_VARIANTS} combinations`);
      output.textContent = used
        ? `${plural(total, "combination")} from ${plural(used, "attribute")}` +
          (problems.length ? `: ${problems.join(", ")}.` : ".")
        : "No options ticked: the product is sold as a single item.";
      output.classList.toggle("over", problems.length > 0);
    });
  }

  document.addEventListener("change", (event) => {
    if (event.target.closest("[data-options-form]")) countCombinations();
  });

  function showRequestError(text) {
    const bar = document.getElementById("request-error");
    if (!bar) return;
    bar.textContent = text;
    bar.hidden = false;
    clearTimeout(showRequestError.timer);
    showRequestError.timer = setTimeout(() => { bar.hidden = true; }, 8000);
  }

  document.addEventListener("htmx:responseError", (event) => {
    const status = event.detail.xhr.status;
    showRequestError(status === 404
      ? "That item no longer exists. Reload the page."
      : `The change wasn't saved (error ${status}). Reload the page and try again.`);
  });
  document.addEventListener("htmx:sendError", () => {
    showRequestError("Couldn't reach the server. Check the connection and try again.");
  });

  document.addEventListener("DOMContentLoaded", () => {
    openRequestedDialogs(document);
    countCombinations();
  });
  document.addEventListener("htmx:afterSettle", (event) => {
    openRequestedDialogs(event.target);
    countCombinations();
  });
})();
