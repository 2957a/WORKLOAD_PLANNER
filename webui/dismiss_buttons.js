// Dialogs are created dynamically; style their close and cancel actions consistently.
function styleDismissButtons(root) {
  const buttons = root.matches?.('button') ? [root] : root.querySelectorAll?.('button') || [];
  for (const button of buttons) {
    if (/^(закрыть|отмена)$/iu.test(button.textContent.trim())) button.classList.add('dismiss-action');
  }
}
styleDismissButtons(document);
new MutationObserver(records => {
  for (const record of records) for (const node of record.addedNodes) {
    if (node.nodeType === Node.ELEMENT_NODE) styleDismissButtons(node);
  }
}).observe(document.body, { childList: true, subtree: true });
